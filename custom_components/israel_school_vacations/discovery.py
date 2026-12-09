"""Read annual calendar notices from the Ministry's public school-year topic."""

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from html.parser import HTMLParser

from aiohttp import ClientError
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, UPDATE_INTERVAL_HOURS
from .coordinator import IsraelSchoolVacationsCoordinator, _dates_from_periods, _parse_vacation_periods, _school_year

BASE = "https://apps.education.gov.il/Mankal/"
CATALOG = BASE + "ajaxservices.asmx/GetHanchayotLeEtzNosim"
PORTAL = "https://parents.education.gov.il/api/data/luachChufshotBeforeLogin/GetLuachChufshotDataBeforeLogin"
LEVELS = ("elementary", "high")
_LOGGER = logging.getLogger(__name__)
ERRORS = (ClientError, TimeoutError, ValueError, KeyError, TypeError)
# Hebrew years in titles omit the thousands digit (e.g. תשפ״ז = 5787).
HEBREW_DIGITS = dict(
    zip("אבגדהוזחטיכלמנסעפצקרשת", (*range(1, 10), *range(10, 100, 10), 100, 200, 300, 400), strict=True)
)
NOTICE = re.compile(r"(?:\./)?(Hodaa\.aspx\?siduri=[0-9]+)", re.I)
# Only the two standard Jewish school titles. Sector-specific calendars and amendments
# carry additional qualifiers, including some with the same opening words.
TITLES = {
    "elementary": re.compile(
        r"(?:מהלך שנת הלימודים ה?YEAR בחינוך הרשמי \(לוח חופשות\) בגני ילדים בבתי ספר יסודיים ובחטיבות הביניים"
        r"|לוח החופשות והחגים בשנת הלימודים YEAR בגני ילדים בבתי ספר יסודיים בחטיבות הביניים)"
        r" ובכל מוסדות החינוך הרשמי"
    ),
    "high": re.compile(r"(?:מהלך|לוח) שנת הלימודים ה?YEAR בחטיבות העליונות \(לוח החופשות\)"),
}


def classify(title: str) -> tuple[int, str] | None:
    title = " ".join(re.sub(r"""[,"׳״']""", "", title).split())
    match = re.search(r"תש[א-ת]{1,4}", title)
    if match:
        year = 5000 + sum(HEBREW_DIGITS[c] for c in match[0]) - 3761
        normalized = title[: match.start()] + "YEAR" + title[match.end() :]
        for level, pattern in TITLES.items():
            if pattern.fullmatch(normalized):
                return year, level
    return None


def candidates(payload, year):
    rows = payload["d"]
    if not isinstance(rows, list):
        raise ValueError("Unexpected Ministry topic response")
    results = {}
    for row in rows:
        key = classify(row["Shem"])
        if key is None or key[0] not in (year, year + 1):
            continue
        path = NOTICE.fullmatch(row["url"])
        if path is None:
            raise ValueError("Invalid Ministry notice URL")
        results.setdefault(key, set()).add(BASE + path[1])
    return results


class NoticeText(HTMLParser):
    """Read the published notice title, status and paragraphs within the circular body."""

    def __init__(self):
        super().__init__()
        self.title = ""
        self.status = None
        self.paragraphs = []
        self.depth = 0
        self.tag = None
        self.parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and attrs.get("name") == "Status":
            self.status = attrs.get("content")
        if tag == "div" and (self.depth or attrs.get("id") == "ctl00_Main_divTochen"):
            self.depth += 1
        if (tag == "h1" and attrs.get("id") == "ctl00_Main_KoteretUC_Koteret") or (tag == "p" and self.depth):
            self.tag = tag
            self.parts = []

    def handle_data(self, data):
        if self.tag:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == self.tag:
            value = " ".join("".join(self.parts).split())
            if tag == "h1":
                self.title = value
            else:
                self.paragraphs.append(value)
            self.tag = None
        if tag == "div" and self.depth:
            self.depth -= 1


def boundary(paragraphs, phrase, month, year):
    month_name = {9: "בספטמבר", 6: "ביוני"}[month]
    dates = {
        date(int(y), month, int(d))
        for text in paragraphs
        if phrase in text
        for d, y in re.findall(rf"(\d{{1,2}})\s+{month_name}\s+(20\d{{2}})", text)
    }
    if len(dates) != 1 or (result := dates.pop()).year != year:
        raise ValueError(f"Missing or ambiguous {phrase} date for {year}")
    return result


def read_notice(html, year, level, week):
    doc = NoticeText()
    doc.feed(html)
    if doc.status != "תקף" or classify(doc.title) != (year, level):
        raise ValueError("Ministry notice title or status does not match the catalog")
    start = boundary(doc.paragraphs, "יתחילו", 9, year)
    ends = [p for p in doc.paragraphs if ("יסודיים" if level == "elementary" else "בחטיבות העליונות") in p]
    ends = [p for p in ends if ("שישה" if week == "five" else "חמישה") not in p]
    last = boundary(ends, "תסתיים השנה", 6, year + 1)
    following = [p for p in doc.paragraphs if "תחל ביום" in p]
    next_start = boundary(following, "תחל ביום", 9, year + 1) if following else None
    periods = _parse_vacation_periods(html)
    if any(not start <= a <= b <= last for _, a, b in periods):
        raise ValueError("Vacation outside the circular's school year")
    periods.append(("חופשת הקיץ", last + timedelta(days=1), (next_start or date(year + 1, 9, 1)) - timedelta(days=1)))
    return periods, next_start


@dataclass
class Calendar:
    urls: dict[str, str]
    periods: dict[str, list[tuple[str, date, date]]]
    next_start: date | None
    updated: datetime

    def dump(self):
        return {
            "urls": self.urls,
            "periods": {k: [(n, a.isoformat(), b.isoformat()) for n, a, b in v] for k, v in self.periods.items()},
            "next_start": self.next_start.isoformat() if self.next_start else None,
            "updated": self.updated.isoformat(),
        }

    @classmethod
    def load(cls, data, year):
        periods = {}
        for level in LEVELS:
            url = data["urls"][level]
            if not isinstance(url, str) or not url.startswith(BASE) or not NOTICE.fullmatch(url[len(BASE) :]):
                raise ValueError("Invalid cached source")
            periods[level] = [(n, date.fromisoformat(a), date.fromisoformat(b)) for n, a, b in data["periods"][level]]
            if not periods[level] or any(
                not isinstance(n, str) or not date(year, 9, 1) <= a <= b < date(year + 1, 10, 1) or (b - a).days > 90
                for n, a, b in periods[level]
            ):
                raise ValueError("Invalid cached vacation")
        opening = date.fromisoformat(data["next_start"]) if data["next_start"] else None
        if opening and (opening.year, opening.month) != (year + 1, 9):
            raise ValueError("Invalid next opening")
        return cls(data["urls"], periods, opening, datetime.fromisoformat(data["updated"]))


class AutomaticCoordinator(IsraelSchoolVacationsCoordinator):
    def __init__(self, hass, entry_id, week):
        super().__init__(hass, entry_id)
        self.source = None
        self.week = week
        self.calendars: dict[int, Calendar] = {}
        self._store = Store(hass, 1, f"{DOMAIN}_{entry_id}_automatic_{week}")
        self.portal_check = None

    def activate(self):
        """Select the validated pair for today, including offline at rollover."""
        self.school_year = _school_year(dt_util.now().date())
        calendar = self.calendars.get(self.school_year)
        self.source = calendar.urls if calendar else None
        self.vacation_periods = calendar.periods if calendar else {}
        self.last_successful_update = calendar.updated if calendar else None
        self.data = _dates_from_periods(calendar.periods) if calendar else None

    async def async_load_cache(self):
        try:
            saved = await self._store.async_load() or {}
            for year in range(self.school_year - 1, self.school_year + 2):
                if str(year) in saved:
                    self.calendars[year] = Calendar.load(saved[str(year)], year)
        except (HomeAssistantError, KeyError, TypeError, ValueError) as err:
            _LOGGER.warning("Unable to load discovered calendar: %s", err)
        self.activate()

    @property
    def expected_start(self):
        year = _school_year(dt_util.now().date())
        target = year + 1 if year in self.calendars else year
        previous = self.calendars.get(target - 1)
        return (previous and previous.next_start) or date(target, 9, 1)

    def has_schedule(self, year):
        return year in self.calendars

    def upcoming_periods(self, level):
        yield from super().upcoming_periods(level)
        if upcoming := self.calendars.get(self.school_year + 1):
            yield from upcoming.periods[level]

    async def read_year(self, year, found):
        urls = {}
        previous = self.calendars.get(year)
        use_cached_urls = previous is not None and all((year, level) not in found for level in LEVELS)
        for level in LEVELS:
            matches = {previous.urls[level]} if use_cached_urls else found.get((year, level), set())
            if len(matches) != 1:
                raise ValueError(f"Expected one {level} calendar for {year}, found {len(matches)}")
            urls[level] = next(iter(matches))
        pages = await asyncio.gather(*(self._fetch(url) for url in urls.values()))
        periods = {}
        openings = set()
        for level, html in zip(LEVELS, pages, strict=True):
            periods[level], opening = read_notice(html, year, level, self.week)
            openings.add(opening)
        if len(openings) != 1:
            raise ValueError("Conflicting next school year opening dates")
        return Calendar(urls, periods, openings.pop(), dt_util.now())

    async def check_portal(self, today):
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(
                PORTAL, params={"month": today.month, "year": today.year, "migzar": 2}, timeout=15
            ) as res:
                res.raise_for_status()
                rows = (await res.json())["monthData"]
            for row in rows:
                if row["date"][:10] == today.isoformat():
                    flags = row["specialDays"]
                    if flags is not None and not isinstance(flags, list):
                        raise ValueError("Invalid portal flags")
                    if not any(r["specialDays"] for r in rows if r["date"][:7] == today.isoformat()[:7]):
                        return "unconfirmed"
                    closed = bool({"vacation", "holiday"}.intersection(flags or []))
                    return "matches" if closed == (today in self.data["elementary"]) else "differs"
        except ERRORS as err:
            _LOGGER.debug("Parent portal cross-check unavailable: %s", err)
        return "unavailable"

    async def _async_update_data(self):
        self.activate()
        today = dt_util.now().date()
        year = self.school_year
        session = async_get_clientsession(self.hass)
        current_error = None
        try:
            async with session.post(CATALOG, json={"nose": 6, "tatNose": 49}, timeout=30) as response:
                response.raise_for_status()
                found = candidates(await response.json(), year)
            for target in (year, year + 1):
                if target != year and not any((target, k) in found for k in LEVELS):
                    continue
                try:
                    calendar = await self.read_year(target, found)
                except ERRORS as err:
                    if target == year:
                        current_error = err
                    else:
                        _LOGGER.warning("Could not validate upcoming school calendar: %s", err)
                else:
                    self.calendars[target] = calendar
            self.calendars = {y: c for y, c in self.calendars.items() if year - 1 <= y <= year + 1}
            self.activate()
            try:
                await self._store.async_save({str(y): c.dump() for y, c in self.calendars.items()})
            except HomeAssistantError as err:
                _LOGGER.warning("Could not cache discovered calendars: %s", err)
            if current_error:
                raise current_error
        except ERRORS as err:
            self._failed_refreshes += 1
            self.update_interval = timedelta(minutes=min(60, 5 * 2 ** min(self._failed_refreshes - 1, 4)))
            raise UpdateFailed(f"Unable to discover the official school calendar: {err}") from err
        self.portal_check = (today, await self.check_portal(today))
        self._failed_refreshes = 0
        self.update_interval = timedelta(hours=UPDATE_INTERVAL_HOURS)
        return self.data
