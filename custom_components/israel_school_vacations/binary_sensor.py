"""Binary sensors for Israeli school vacations."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SCHOOL_YEAR_SOURCES
from .coordinator import IsraelSchoolVacationsCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up vacation and next-year coverage sensors."""
    coordinator: IsraelSchoolVacationsCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            IsraelSchoolVacationSensor(coordinator, "elementary", "Elementary Vacation"),
            IsraelSchoolVacationSensor(coordinator, "high", "High Vacation"),
            IsraelSchoolYearScheduleMissingSensor(coordinator),
        ]
    )


class IsraelSchoolVacationSensor(CoordinatorEntity[IsraelSchoolVacationsCoordinator], BinarySensorEntity):
    """Represent whether the current day is an official school vacation."""

    _attr_has_entity_name = True
    _attr_attribution = "Israeli Ministry of Education school calendar"

    def __init__(
        self,
        coordinator: IsraelSchoolVacationsCoordinator,
        level: str,
        name: str,
    ) -> None:
        super().__init__(coordinator)
        self.level = level
        self._attr_name = name
        self._attr_unique_id = f"{DOMAIN}_{level}_vacation"
        self._attr_suggested_object_id = f"{level}_vacation"

    @property
    def available(self) -> bool:
        """Do not report off for school years without a published schedule."""
        if self.coordinator.data is None:
            return False
        source = SCHOOL_YEAR_SOURCES.get(self.coordinator.school_year)
        if source is None:
            return False
        today = dt_util.now().date()
        return date(self.coordinator.school_year, 9, 1) <= today <= date(self.coordinator.school_year + 1, 8, 31)

    @property
    def is_on(self) -> bool | None:
        """Return whether today falls inside a school vacation."""
        if not self.available or self.coordinator.data is None:
            return None
        return dt_util.now().date() in self.coordinator.data[self.level]

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        """Expose the official source and data freshness."""
        source = self.coordinator.source
        vacation_end_date = None
        if self.is_on is True and self.coordinator.data is not None:
            vacation_dates = self.coordinator.data[self.level]
            vacation_end_date = dt_util.now().date()
            while vacation_end_date + timedelta(days=1) in vacation_dates:
                vacation_end_date += timedelta(days=1)

        if source is None:
            return {
                "school_year": f"{self.coordinator.school_year}-{self.coordinator.school_year + 1}",
                "source_status": "unsupported_school_year",
                "last_successful_update": None,
                "vacation_end_date": None,
            }
        return {
            "school_year": f"{self.coordinator.school_year}-{self.coordinator.school_year + 1}",
            "source_url": source[self.level],
            "source_status": "current" if self.coordinator.last_update_success else "stale",
            "last_successful_update": (
                self.coordinator.last_successful_update.isoformat() if self.coordinator.last_successful_update else None
            ),
            "vacation_end_date": vacation_end_date.isoformat() if vacation_end_date else None,
        }


class IsraelSchoolYearScheduleMissingSensor(CoordinatorEntity[IsraelSchoolVacationsCoordinator], BinarySensorEntity):
    """Report when the next school year starts without a complete source."""

    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_name = "Next School Year Schedule Missing"
    _attr_unique_id = f"{DOMAIN}_next_school_year_schedule_missing"
    _attr_suggested_object_id = "next_school_year_schedule_missing"
    _attr_attribution = "Israeli Ministry of Education school calendar"

    @property
    def is_on(self) -> bool:
        """Turn on when the official start date arrives without both schedules."""
        latest_year = max(SCHOOL_YEAR_SOURCES)
        latest_source = SCHOOL_YEAR_SOURCES[latest_year]
        start_date = latest_source["next_school_year_start"]
        next_year_source = SCHOOL_YEAR_SOURCES.get(start_date.year, {})
        required_fields = ("elementary", "high", "elementary_last_day", "high_last_day")
        source_available = all(next_year_source.get(field) for field in required_fields)
        return dt_util.now().date() >= start_date and not source_available

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Expose which school year and start date this sensor is watching."""
        latest_source = SCHOOL_YEAR_SOURCES[max(SCHOOL_YEAR_SOURCES)]
        start_date = latest_source["next_school_year_start"]
        return {
            "school_year": f"{start_date.year}-{start_date.year + 1}",
            "expected_start_date": start_date.isoformat(),
        }

    async def async_added_to_hass(self) -> None:
        """Re-evaluate at midnight so the sensor turns on on the start date."""
        await super().async_added_to_hass()
        self.async_on_remove(async_track_time_change(self.hass, self._handle_midnight, hour=0, minute=0, second=0))

    @callback
    def _handle_midnight(self, now: datetime) -> None:
        """Update the diagnostic sensor daily and refresh calendars at year rollover."""
        self.async_write_ha_state()
        if now.month == 9 and now.day == 1:
            self.hass.async_create_task(self.coordinator.async_request_refresh())
