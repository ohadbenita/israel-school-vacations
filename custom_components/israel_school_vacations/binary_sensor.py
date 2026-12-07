"""Binary sensors for Israeli school vacations."""

from __future__ import annotations

from datetime import date, timedelta

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SCHOOL_YEAR_SOURCES
from .coordinator import IsraelSchoolVacationsCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up elementary and high-school vacation sensors."""
    coordinator: IsraelSchoolVacationsCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            IsraelSchoolVacationSensor(coordinator, "elementary", "Elementary Vacation"),
            IsraelSchoolVacationSensor(coordinator, "high", "High Vacation"),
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
