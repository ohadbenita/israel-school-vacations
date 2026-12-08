"""Tests for reading the Ministry's school calendar table."""

from datetime import date
from pathlib import Path

import pytest

from custom_components.israel_school_vacations.coordinator import _parse_vacations

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_official_calendar_dates_and_school_day_notes() -> None:
    """Parse ranges while excluding holidays explicitly marked as school days."""
    elementary = _parse_vacations((FIXTURES / "elementary.html").read_text())
    high = _parse_vacations((FIXTURES / "high.html").read_text())

    assert date(2026, 12, 7) in elementary
    assert date(2026, 12, 7) in high
    assert date(2026, 9, 30) in elementary
    assert date(2026, 10, 4) not in elementary
    assert date(2026, 9, 30) in high
    assert date(2026, 10, 4) in high
    assert date(2026, 11, 9) not in elementary
    assert date(2026, 11, 9) not in high
    assert date(2027, 4, 20) in elementary
    assert date(2027, 5, 25) not in elementary
    assert date(2026, 9, 20) in high
    assert date(2026, 9, 21) in high


def test_reject_unparseable_vacation_dates() -> None:
    """Do not accept a partial schedule when a known vacation row changes format."""
    html = (FIXTURES / "elementary.html").read_text()
    html = html.replace("6 - 12 בדצמבר 2026", "לא פורסם", 1)

    with pytest.raises(ValueError, match="Unable to parse Ministry vacation dates for חנוכה"):
        _parse_vacations(html)


def test_reject_calendar_missing_a_major_vacation_period() -> None:
    """Do not accept a partial calendar when an entire vacation row disappears."""
    html = (FIXTURES / "elementary.html").read_text()
    html = html.replace(
        "<tr><td>פסח</td><td>13 - 28 באפריל 2027</td><td>אסרו חג פסח הוא יום לימודים.</td></tr>",
        "",
    )

    with pytest.raises(ValueError, match="missing required vacation period: פסח"):
        _parse_vacations(html)
