"""Fetch and parse the official Ministry of Education school calendars."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import date, datetime, timedelta
from html.parser import HTMLParser

from aiohttp import ClientError
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SCHOOL_YEAR_SOURCES, UPDATE_INTERVAL_HOURS

_LOGGER = logging.getLogger(__name__)

_MONTHS = {
    "בינואר": 1,
    "ינואר": 1,
    "בפברואר": 2,
    "פברואר": 2,
    "במרץ": 3,
    "במרס": 3,
    "מרץ": 3,
    "מרס": 3,
    "באפריל": 4,
    "אפריל": 4,
    "במאי": 5,
    "מאי": 5,
    "ביוני": 6,
    "יוני": 6,
    "ביולי": 7,
    "יולי": 7,
    "באוגוסט": 8,
    "אוגוסט": 8,
    "בספטמבר": 9,
    "ספטמבר": 9,
    "באוקטובר": 10,
    "אוקטובר": 10,
    "בנובמבר": 11,
    "נובמבר": 11,
    "בדצמבר": 12,
    "דצמבר": 12,
}
_MONTH_PATTERN = "|".join(re.escape(month) for month in sorted(_MONTHS, key=len, reverse=True))
_VACATION_TERMS = ("ראש השנה", "יום הכיפורים", "חנוכה", "פורים", "פסח", "סוכות")
_DASH = r"(?:-|–|—|−)"
_SAME_MONTH_RANGE = re.compile(
    rf"(?P<start>\d{{1,2}})\s*{_DASH}\s*(?P<end>\d{{1,2}})\s+(?P<month>{_MONTH_PATTERN})\s+(?P<year>20\d{{2}})"
)
_CROSS_MONTH_RANGE = re.compile(
    rf"(?P<start>\d{{1,2}})\s+(?P<start_month>{_MONTH_PATTERN})\s*{_DASH}\s*"
    rf"(?P<end>\d{{1,2}})\s*(?P<end_month>{_MONTH_PATTERN})\s+(?P<year>20\d{{2}})"
)
_SINGLE_DATE = re.compile(rf"(?P<day>\d{{1,2}})\s+(?P<month>{_MONTH_PATTERN})\s+(?P<year>20\d{{2}})")


class _CalendarTableParser(HTMLParser):
    """Collect table rows from the Ministry's published HTML circular."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self._table_stack: list[list[list[str]]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            table: list[list[str]] = []
            self.tables.append(table)
            self._table_stack.append(table)
        elif tag == "tr" and self._table_stack:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row and self._table_stack:
                self._table_stack[-1].append(self._row)
            self._row = None
        elif tag == "table" and self._table_stack:
            self._table_stack.pop()


def _parse_dates(text: str) -> tuple[date, date] | None:
    """Read one Gregorian date or date range from a Ministry table cell."""
    match = _CROSS_MONTH_RANGE.search(text)
    if match:
        return (
            date(int(match["year"]), _MONTHS[match["start_month"]], int(match["start"])),
            date(int(match["year"]), _MONTHS[match["end_month"]], int(match["end"])),
        )

    match = _SAME_MONTH_RANGE.search(text)
    if match:
        month = _MONTHS[match["month"]]
        year = int(match["year"])
        return date(year, month, int(match["start"])), date(year, month, int(match["end"]))

    match = _SINGLE_DATE.search(text)
    if match:
        day = date(int(match["year"]), _MONTHS[match["month"]], int(match["day"]))
        return day, day
    return None


def _parse_vacation_periods(html: str) -> list[tuple[str, date, date]]:
    """Extract named school-vacation periods from the circular."""
    parser = _CalendarTableParser()
    parser.feed(html)

    calendar_tables = []
    for table in parser.tables:
        rows = [row for row in table if len(row) >= 2]
        recognized = sum(any(term in row[0] for term in _VACATION_TERMS) for row in rows)
        if recognized >= 4:
            calendar_tables.append((recognized, rows))
    if not calendar_tables:
        raise ValueError("Ministry circular did not contain a recognizable school calendar")

    # Student calendars precede staff calendars in the official circular.
    _, rows = max(calendar_tables, key=lambda item: item[0])
    vacations: list[tuple[str, date, date]] = []
    previous_end: date | None = None
    for cells in rows:
        title = cells[0].replace("*", "").strip()
        notes = cells[2] if len(cells) > 2 else ""
        if "יום לימודים" in notes:
            school_day = notes.split("יום לימודים", 1)[0].strip().removesuffix("הוא").strip()
            if school_day.startswith("יום ") and not title.startswith("יום "):
                school_day = school_day.removeprefix("יום ")
            if school_day == title:
                continue
        interval = _parse_dates(cells[1])
        if interval is None:
            # shortcut: only known titles fail closed; extend terms when the Ministry adds vacation categories.
            if any(term in title for term in _VACATION_TERMS):
                raise ValueError(f"Unable to parse Ministry vacation dates for {title}")
            continue
        start, end = interval
        if title == "חג הסוכות" and start == end and previous_end is not None:
            # The secondary-school circular gives Sukkot's end in Gregorian dates only.
            start = previous_end + timedelta(days=1)
        if end < start:
            start, end = end, start
        if (end - start).days > 90:
            raise ValueError("Ministry circular contained an invalid school vacation range")
        vacations.append((title, start, end))
        previous_end = end
    if not vacations:
        raise ValueError("Ministry circular contained no parseable vacation dates")
    return vacations


def _parse_vacations(html: str) -> set[date]:
    """Extract school-closed dates from the circular's first school calendar."""
    return {day for _, start, end in _parse_vacation_periods(html) for day in _date_range(start, end)}


def _school_year(today: date) -> int:
    """Return the September-start year for the current school year."""
    return today.year if today.month >= 9 else today.year - 1


class IsraelSchoolVacationsCoordinator(DataUpdateCoordinator[dict[str, set[date]]]):
    """Fetch both official calendars daily."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.school_year = _school_year(dt_util.now().date())
        self.source = SCHOOL_YEAR_SOURCES.get(self.school_year)
        self.last_successful_update: datetime | None = None
        self.vacation_periods: dict[str, list[tuple[str, date, date]]] = {}
        super().__init__(
            hass,
            logger=_LOGGER,
            name=DOMAIN,
            update_interval=timedelta(hours=UPDATE_INTERVAL_HOURS),
        )

    async def _fetch(self, url: str) -> str:
        session = async_get_clientsession(self.hass)
        async with session.get(url, timeout=30) as response:
            response.raise_for_status()
            return await response.text()

    async def _async_update_data(self) -> dict[str, set[date]]:
        """Fetch and parse the current year's Ministry circulars."""
        if self.source is None:
            return {}
        try:
            elementary_html, high_html = await asyncio.gather(
                self._fetch(self.source["elementary"]),
                self._fetch(self.source["high"]),
            )
            periods = {
                "elementary": _parse_vacation_periods(elementary_html),
                "high": _parse_vacation_periods(high_html),
            }
            for level in periods:
                periods[level].append(
                    (
                        "חופשת הקיץ",
                        self.source[f"{level}_last_day"] + timedelta(days=1),
                        date(self.school_year + 1, 8, 31),
                    )
                )
            data = {
                level: {day for _, start, end in level_periods for day in _date_range(start, end)}
                for level, level_periods in periods.items()
            }
        except (TimeoutError, ClientError, ValueError) as err:
            raise UpdateFailed(f"Unable to read the Ministry school calendar: {err}") from err
        self.vacation_periods = periods
        self.last_successful_update = dt_util.now()
        return data


def _date_range(start: date, end: date) -> set[date]:
    """Return all dates in an inclusive range."""
    return {start + timedelta(days=offset) for offset in range((end - start).days + 1)}
