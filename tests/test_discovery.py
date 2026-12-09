"""Exercise Ministry discovery and rollback through Home Assistant config entries."""

import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.israel_school_vacations.const import DOMAIN

FIXTURES = Path(__file__).parent / "fixtures" / "discovery"


@pytest.mark.parametrize(
    ("today", "elementary", "high", "end"),
    [
        ("2025-12-20", "on", "on", "2025-12-22"),
        ("2026-10-04", "off", "on", "2026-10-04"),
    ],
)
async def test_official_publication_cycles(hass, aioclient_mock, today, elementary, high, end):
    entry = MockConfigEntry(domain=DOMAIN, options={"reader": "automatic", "school_week": "five"})
    entry.add_to_hass(hass)
    now = datetime.fromisoformat(today).replace(tzinfo=ZoneInfo("Asia/Jerusalem"))
    mock_ministry(aioclient_mock, now)
    with patch("homeassistant.util.dt.now", return_value=now):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert hass.states.get("binary_sensor.elementary_vacation").state == elementary
        state = hass.states.get("binary_sensor.high_vacation")
        assert state.state == high
        assert state.attributes["vacation_end_date"] == end
        assert hass.states.get("binary_sensor.next_school_year_schedule_missing").state == "off"


def mock_ministry(mock, now, *, rows=None):
    catalog = json.loads((FIXTURES / "catalog.json").read_text())
    mock.post(
        "https://apps.education.gov.il/Mankal/ajaxservices.asmx/GetHanchayotLeEtzNosim",
        json=catalog if rows is None else {"d": rows},
    )
    for notice in FIXTURES.glob("*.html"):
        mock.get(f"https://apps.education.gov.il/Mankal/Hodaa.aspx?siduri={notice.stem}", text=notice.read_text())
    mock.get(
        "https://parents.education.gov.il/api/data/luachChufshotBeforeLogin/GetLuachChufshotDataBeforeLogin"
        f"?month={now.month}&year={now.year}&migzar=2",
        json={
            "monthData": [
                {
                    "date": now.date().isoformat() + "T00:00:00",
                    "specialDays": ["vacation"] if now.month == 12 else None,
                },
                {"date": now.date().replace(day=1).isoformat() + "T00:00:00", "specialDays": ["holiday"]},
            ]
        },
    )


@pytest.mark.parametrize(("week", "summer"), [("five", "2026-06-19"), ("six", "2026-06-20")])
async def test_school_week_changes_only_high_school_summer(hass, aioclient_mock, week, summer):
    entry = MockConfigEntry(domain=DOMAIN, options={"reader": "automatic", "school_week": week})
    entry.add_to_hass(hass)
    now = datetime(2026, 6, 15, tzinfo=ZoneInfo("Asia/Jerusalem"))
    mock_ministry(aioclient_mock, now)
    with patch("homeassistant.util.dt.now", return_value=now):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert hass.states.get("sensor.next_high_school_vacation").state == summer
        assert hass.states.get("sensor.next_elementary_vacation").state == "2026-07-01"


async def test_prefetched_pair_survives_offline_rollover_and_restart(hass, aioclient_mock):
    entry = MockConfigEntry(domain=DOMAIN, options={"reader": "automatic"})
    entry.add_to_hass(hass)
    now = datetime(2026, 8, 30, tzinfo=ZoneInfo("Asia/Jerusalem"))
    mock_ministry(aioclient_mock, now)
    with patch("homeassistant.util.dt.now", return_value=now):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert hass.states.get("sensor.next_elementary_vacation").state == "2026-09-11"
        assert await hass.config_entries.async_unload(entry.entry_id)
    aioclient_mock.clear_requests()
    aioclient_mock.post("https://apps.education.gov.il/Mankal/ajaxservices.asmx/GetHanchayotLeEtzNosim", status=503)
    with patch("homeassistant.util.dt.now", return_value=now.replace(month=10, day=4)):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert hass.states.get("binary_sensor.high_vacation").state == "on"
        assert hass.states.get("binary_sensor.elementary_vacation").attributes["source_status"] == "stale"
        assert hass.states.get("binary_sensor.next_school_year_schedule_missing").state == "off"


@pytest.mark.parametrize("invalid", ["partial", "ambiguous", "foreign_url", "inactive"])
async def test_invalid_pair_never_clears_missing_alert(hass, aioclient_mock, invalid):
    entry = MockConfigEntry(domain=DOMAIN, options={"reader": "automatic"})
    entry.add_to_hass(hass)
    now = datetime(2026, 10, 4, tzinfo=ZoneInfo("Asia/Jerusalem"))
    rows = json.loads((FIXTURES / "catalog.json").read_text())["d"]
    high = next(row for row in rows if row["url"].endswith("=363"))
    if invalid == "partial":
        rows.remove(high)
    elif invalid == "ambiguous":
        rows.append(dict(high, url="./Hodaa.aspx?siduri=999"))
    elif invalid == "foreign_url":
        high["url"] = "https://example.org/Hodaa.aspx?siduri=363"
    else:
        aioclient_mock.get(
            "https://apps.education.gov.il/Mankal/Hodaa.aspx?siduri=363",
            text=(FIXTURES / "363.html").read_text().replace('content="תקף"', 'content="לא תקף"'),
        )
    mock_ministry(aioclient_mock, now, rows=rows)
    with patch("homeassistant.util.dt.now", return_value=now):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert hass.states.get("binary_sensor.elementary_vacation").state == "unavailable"
        assert hass.states.get("binary_sensor.high_vacation").state == "unavailable"
        assert hass.states.get("binary_sensor.next_school_year_schedule_missing").state == "on"


@pytest.mark.parametrize(
    ("payload", "check"),
    [
        ({"monthData": [{"date": "2026-10-04T00:00:00", "specialDays": ["holiday"]}]}, "differs"),
        ({"monthData": [{"date": "2026-10-04T00:00:00", "specialDays": None}]}, "unconfirmed"),
        ({"monthData": None}, "unavailable"),
        (None, "unavailable"),
    ],
)
async def test_json_cross_check_is_advisory(hass, aioclient_mock, payload, check):
    entry = MockConfigEntry(domain=DOMAIN, options={"reader": "automatic"})
    entry.add_to_hass(hass)
    now = datetime(2026, 10, 4, tzinfo=ZoneInfo("Asia/Jerusalem"))
    aioclient_mock.get(
        "https://parents.education.gov.il/api/data/luachChufshotBeforeLogin/GetLuachChufshotDataBeforeLogin"
        "?month=10&year=2026&migzar=2",
        json=payload,
        status=200 if payload else 503,
    )
    mock_ministry(aioclient_mock, now)
    with patch("homeassistant.util.dt.now", return_value=now):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        elementary = hass.states.get("binary_sensor.elementary_vacation")
        assert elementary.attributes["parent_portal_check"] == check
        assert elementary.state == "off"
        assert hass.states.get("binary_sensor.high_vacation").state == "on"


async def test_ui_can_switch_back_to_bundled_reader(hass, aioclient_mock):
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    now = datetime(2026, 10, 4, tzinfo=ZoneInfo("Asia/Jerusalem"))
    mock_ministry(aioclient_mock, now)
    for level, notice in [("elementary", 362), ("high", 363)]:
        aioclient_mock.get(
            f"https://apps.education.gov.il/mankal/Hodaa.aspx?siduri={notice}",
            text=(FIXTURES.parent / f"{level}.html").read_text(),
        )
    with patch("homeassistant.util.dt.now", return_value=now):
        assert await hass.config_entries.async_setup(entry.entry_id)
        for reader in ["automatic", "pinned"]:
            flow = await hass.config_entries.options.async_init(entry.entry_id)
            result = await hass.config_entries.options.async_configure(
                flow["flow_id"], user_input={"reader": reader, "school_week": "six"}
            )
            assert result["type"] == "create_entry"
            await hass.async_block_till_done()
            elementary = hass.states.get("binary_sensor.elementary_vacation")
            assert elementary.state == "off"
            assert ("parent_portal_check" in elementary.attributes) == (reader == "automatic")
