"""Home Assistant setup and sensor tests."""

from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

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
    missing_schedule = hass.states.get("binary_sensor.next_school_year_schedule_missing")
    assert missing_schedule is not None and missing_schedule.state == STATE_ON
    assert missing_schedule.attributes["school_year"] == "2027-2028"
