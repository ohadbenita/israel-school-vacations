"""Home Assistant setup and sensor tests."""

from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.israel_school_vacations.const import DOMAIN, SCHOOL_YEAR_SOURCES

FIXTURES = Path(__file__).parent / "fixtures"


async def test_config_flow_adds_calendar(hass: HomeAssistant) -> None:
    """The integration can be installed from the UI without configuration."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input={})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Israel School Vacations"


async def test_setup_marks_hanukkah_as_vacation(hass: HomeAssistant) -> None:
    """Loading the entry fetches both official calendars and updates sensors."""
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    source = SCHOOL_YEAR_SOURCES[2026]
    responses = {
        source["elementary"]: (FIXTURES / "elementary.html").read_text(),
        source["high"]: (FIXTURES / "high.html").read_text(),
    }
    now = datetime(2026, 12, 7, 12, tzinfo=ZoneInfo("Asia/Jerusalem"))

    with (
        patch("homeassistant.util.dt.now", return_value=now),
        patch(
            "custom_components.israel_school_vacations.coordinator.IsraelSchoolVacationsCoordinator._fetch",
            new_callable=AsyncMock,
            side_effect=responses.__getitem__,
        ) as fetch,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert fetch.await_count == 2

    elementary = hass.states.get("binary_sensor.elementary_vacation")
    high = hass.states.get("binary_sensor.high_vacation")
    missing_schedule = hass.states.get("binary_sensor.next_school_year_schedule_missing")
    assert elementary is not None and elementary.state == STATE_ON
    assert high is not None and high.state == STATE_ON
    assert missing_schedule is not None and missing_schedule.state == STATE_OFF
    assert missing_schedule.attributes["expected_start_date"] == "2027-09-01"
    assert elementary.attributes["source_url"] == source["elementary"]
    assert elementary.attributes["source_status"] == "current"
    assert elementary.attributes["school_year"] == "2026-2027"
    assert elementary.attributes["vacation_end_date"] == "2026-12-12"
    assert high.attributes["vacation_end_date"] == "2026-12-12"


async def test_setup_recovers_when_first_calendar_request_fails(hass: HomeAssistant) -> None:
    """Load the integration during an outage and recover when the source returns."""
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    now = datetime(2026, 9, 24, 12, tzinfo=ZoneInfo("Asia/Jerusalem"))

    with (
        patch("homeassistant.util.dt.now", return_value=now),
        patch(
            "custom_components.israel_school_vacations.coordinator.IsraelSchoolVacationsCoordinator._fetch",
            new_callable=AsyncMock,
            side_effect=TimeoutError,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    elementary = hass.states.get("binary_sensor.elementary_vacation")
    assert elementary is not None and elementary.state == STATE_UNAVAILABLE
    coordinator = hass.data[DOMAIN][entry.entry_id]
    source = SCHOOL_YEAR_SOURCES[2026]
    responses = {
        source["elementary"]: (FIXTURES / "elementary.html").read_text(),
        source["high"]: (FIXTURES / "high.html").read_text(),
    }

    with (
        patch("homeassistant.util.dt.now", return_value=now),
        patch(
            "custom_components.israel_school_vacations.coordinator.IsraelSchoolVacationsCoordinator._fetch",
            new_callable=AsyncMock,
            side_effect=responses.__getitem__,
        ),
    ):
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    elementary = hass.states.get("binary_sensor.elementary_vacation")
    assert elementary is not None and elementary.state != STATE_UNAVAILABLE
    assert elementary.attributes["source_status"] == "current"


async def test_cached_calendar_survives_restart_when_source_is_offline(hass: HomeAssistant) -> None:
    """Keep the last official calendar available as stale data after a restart outage."""
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    source = SCHOOL_YEAR_SOURCES[2026]
    responses = {
        source["elementary"]: (FIXTURES / "elementary.html").read_text(),
        source["high"]: (FIXTURES / "high.html").read_text(),
    }
    now = datetime(2026, 12, 7, 12, tzinfo=ZoneInfo("Asia/Jerusalem"))

    with (
        patch("homeassistant.util.dt.now", return_value=now),
        patch(
            "custom_components.israel_school_vacations.coordinator.IsraelSchoolVacationsCoordinator._fetch",
            new_callable=AsyncMock,
            side_effect=responses.__getitem__,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert hass.states.get("binary_sensor.elementary_vacation").state == STATE_ON
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()

    with (
        patch("homeassistant.util.dt.now", return_value=now),
        patch(
            "custom_components.israel_school_vacations.coordinator.IsraelSchoolVacationsCoordinator._fetch",
            new_callable=AsyncMock,
            side_effect=TimeoutError,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    elementary = hass.states.get("binary_sensor.elementary_vacation")
    assert elementary is not None and elementary.state == STATE_ON
    assert elementary.attributes["source_status"] == "stale"
    assert elementary.attributes["last_successful_update"] is not None


async def test_next_vacation_sensors_report_name_and_end_date(hass: HomeAssistant) -> None:
    """Upcoming vacation sensors expose each school's next start, name, and end."""
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    source = SCHOOL_YEAR_SOURCES[2026]
    responses = {
        source["elementary"]: (FIXTURES / "elementary.html").read_text(),
        source["high"]: (FIXTURES / "high.html").read_text(),
    }
    now = datetime(2026, 9, 24, 12, tzinfo=ZoneInfo("Asia/Jerusalem"))

    with (
        patch("homeassistant.util.dt.now", return_value=now),
        patch(
            "custom_components.israel_school_vacations.coordinator.IsraelSchoolVacationsCoordinator._fetch",
            new_callable=AsyncMock,
            side_effect=responses.__getitem__,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    elementary = hass.states.get("sensor.next_elementary_vacation")
    high = hass.states.get("sensor.next_high_school_vacation")
    assert elementary is not None and elementary.state == "2026-09-25"
    assert elementary.attributes["vacation_name"] == "חג הסוכות"
    assert elementary.attributes["expected_end_date"] == "2026-10-03"
    assert high is not None and high.state == "2026-09-25"
    assert high.attributes["vacation_name"] == "חג הסוכות"
    assert high.attributes["expected_end_date"] == "2026-10-04"


async def test_next_vacation_sensors_report_stale_data_and_recover(hass: HomeAssistant) -> None:
    """Keep upcoming dates visible but mark them stale until a refresh succeeds."""
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    source = SCHOOL_YEAR_SOURCES[2026]
    responses = {
        source["elementary"]: (FIXTURES / "elementary.html").read_text(),
        source["high"]: (FIXTURES / "high.html").read_text(),
    }
    now = datetime(2026, 9, 24, 12, tzinfo=ZoneInfo("Asia/Jerusalem"))

    with (
        patch("homeassistant.util.dt.now", return_value=now),
        patch(
            "custom_components.israel_school_vacations.coordinator.IsraelSchoolVacationsCoordinator._fetch",
            new_callable=AsyncMock,
            side_effect=responses.__getitem__,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    sensor = hass.states.get("sensor.next_elementary_vacation")
    assert sensor is not None and sensor.attributes["source_status"] == "current"
    last_success = sensor.attributes["last_successful_update"]
    coordinator = hass.data[DOMAIN][entry.entry_id]

    with patch(
        "custom_components.israel_school_vacations.coordinator.IsraelSchoolVacationsCoordinator._fetch",
        new_callable=AsyncMock,
        side_effect=TimeoutError,
    ):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert coordinator.update_interval == timedelta(minutes=5)

        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert coordinator.update_interval == timedelta(minutes=10)

    sensor = hass.states.get("sensor.next_elementary_vacation")
    assert sensor is not None and sensor.attributes["source_status"] == "stale"
    assert sensor.attributes["last_successful_update"] == last_success

    with patch(
        "custom_components.israel_school_vacations.coordinator.IsraelSchoolVacationsCoordinator._fetch",
        new_callable=AsyncMock,
        side_effect=responses.__getitem__,
    ):
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    sensor = hass.states.get("sensor.next_elementary_vacation")
    assert sensor is not None and sensor.attributes["source_status"] == "current"
    assert sensor.attributes["last_successful_update"] != last_success
    assert coordinator.update_interval == timedelta(hours=24)


async def test_next_vacation_sensors_include_summer(hass: HomeAssistant) -> None:
    """Summer vacation starts after each level's official last school day."""
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    source = SCHOOL_YEAR_SOURCES[2026]
    responses = {
        source["elementary"]: (FIXTURES / "elementary.html").read_text(),
        source["high"]: (FIXTURES / "high.html").read_text(),
    }
    now = datetime(2027, 6, 15, 12, tzinfo=ZoneInfo("Asia/Jerusalem"))

    with (
        patch("homeassistant.util.dt.now", return_value=now),
        patch(
            "custom_components.israel_school_vacations.coordinator.IsraelSchoolVacationsCoordinator._fetch",
            new_callable=AsyncMock,
            side_effect=responses.__getitem__,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    elementary = hass.states.get("sensor.next_elementary_vacation")
    high = hass.states.get("sensor.next_high_school_vacation")
    assert elementary is not None and elementary.state == "2027-07-01"
    assert elementary.attributes["vacation_name"] == "חופשת הקיץ"
    assert elementary.attributes["expected_end_date"] == "2027-08-31"
    assert high is not None and high.state == "2027-06-21"
    assert high.attributes["vacation_name"] == "חופשת הקיץ"
    assert high.attributes["expected_end_date"] == "2027-08-31"


async def test_unsupported_school_year_is_unavailable(hass: HomeAssistant) -> None:
    """Unknown years fail closed and do not make a network request."""
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    now = datetime(2027, 9, 1, 12, tzinfo=ZoneInfo("Asia/Jerusalem"))

    with (
        patch("homeassistant.util.dt.now", return_value=now),
        patch(
            "custom_components.israel_school_vacations.coordinator.IsraelSchoolVacationsCoordinator._fetch",
            new_callable=AsyncMock,
        ) as fetch,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    fetch.assert_not_awaited()
    assert hass.states.get("binary_sensor.elementary_vacation").state == STATE_UNAVAILABLE
    assert hass.states.get("binary_sensor.high_vacation").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.next_elementary_vacation").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.next_high_school_vacation").state == STATE_UNAVAILABLE
    missing_schedule = hass.states.get("binary_sensor.next_school_year_schedule_missing")
    assert missing_schedule is not None and missing_schedule.state == STATE_ON
    assert missing_schedule.attributes["school_year"] == "2027-2028"


async def test_calendar_refreshes_for_new_school_year_at_midnight(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Switch to the newly supported source when September 1 arrives without a restart."""
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    source = SCHOOL_YEAR_SOURCES[2026]
    next_source = {
        "elementary": "https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=462",
        "high": "https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=463",
        "elementary_last_day": date(2028, 6, 30),
        "high_last_day": date(2028, 6, 20),
        "next_school_year_start": date(2028, 9, 1),
    }
    monkeypatch.setitem(SCHOOL_YEAR_SOURCES, 2027, next_source)
    next_year_fixtures = {
        level: html.replace("2027", "__NEXT__").replace("2026", "2027").replace("__NEXT__", "2028")
        for level, html in {
            "elementary": (FIXTURES / "elementary.html").read_text(),
            "high": (FIXTURES / "high.html").read_text(),
        }.items()
    }
    responses = {
        source["elementary"]: (FIXTURES / "elementary.html").read_text(),
        source["high"]: (FIXTURES / "high.html").read_text(),
        next_source["elementary"]: next_year_fixtures["elementary"],
        next_source["high"]: next_year_fixtures["high"],
    }
    now = [datetime(2027, 8, 31, 23, 59, tzinfo=ZoneInfo("Asia/Jerusalem"))]

    with (
        patch("homeassistant.util.dt.now", side_effect=lambda: now[0]),
        patch(
            "custom_components.israel_school_vacations.coordinator.IsraelSchoolVacationsCoordinator._fetch",
            new_callable=AsyncMock,
            side_effect=responses.__getitem__,
        ) as fetch,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert fetch.await_count == 2

        now[0] = datetime(2027, 9, 1, 0, 0, tzinfo=ZoneInfo("Asia/Jerusalem"))
        async_fire_time_changed(hass, now[0])
        coordinator = hass.data[DOMAIN][entry.entry_id]
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    assert fetch.await_count >= 4
    assert {call.args[0] for call in fetch.await_args_list[-2:]} == {
        next_source["elementary"],
        next_source["high"],
    }
    assert coordinator.school_year == 2027
    assert coordinator.data is not None
    assert coordinator.vacation_periods["elementary"]
    elementary = hass.states.get("sensor.next_elementary_vacation")
    assert elementary is not None and elementary.state == "2027-09-11"
