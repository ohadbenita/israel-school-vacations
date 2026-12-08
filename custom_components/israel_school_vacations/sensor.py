"""Upcoming school-vacation date sensors."""

from __future__ import annotations

from datetime import date

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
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
    """Set up next-vacation sensors."""
    coordinator: IsraelSchoolVacationsCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            IsraelSchoolVacationDateSensor(coordinator, "elementary", "Elementary"),
            IsraelSchoolVacationDateSensor(coordinator, "high", "High School"),
        ]
    )


class IsraelSchoolVacationDateSensor(CoordinatorEntity[IsraelSchoolVacationsCoordinator], SensorEntity):
    """Report the next vacation start, name, and expected end date."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.DATE
    _attr_attribution = "Israeli Ministry of Education school calendar"

    def __init__(self, coordinator: IsraelSchoolVacationsCoordinator, level: str, name: str) -> None:
        super().__init__(coordinator)
        self.level = level
        self._attr_name = f"Next {name} Vacation"
        object_id = "high_school" if level == "high" else level
        self._attr_unique_id = f"{DOMAIN}_next_{object_id}_vacation"
        self._attr_suggested_object_id = f"next_{object_id}_vacation"

    @property
    def _next_vacation(self) -> tuple[str, date, date] | None:
        """Return the next vacation that starts after today."""
        today = dt_util.now().date()
        return min(
            (period for period in self.coordinator.vacation_periods.get(self.level, []) if period[1] > today),
            key=lambda period: period[1],
            default=None,
        )

    @property
    def available(self) -> bool:
        """Require a current, supported calendar and a known upcoming vacation."""
        return (
            self.coordinator.data is not None
            and self.coordinator.source is not None
            and SCHOOL_YEAR_SOURCES.get(self.coordinator.school_year) is not None
            and self._next_vacation is not None
        )

    @property
    def native_value(self) -> date | None:
        """Return the next vacation start date."""
        vacation = self._next_vacation
        return vacation[1] if vacation else None

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        """Expose the next vacation and the freshness of its calendar."""
        vacation = self._next_vacation
        return {
            "vacation_name": vacation[0] if vacation else None,
            "expected_end_date": vacation[2].isoformat() if vacation else None,
            "source_status": "current" if self.coordinator.last_update_success else "stale",
            "last_successful_update": (
                self.coordinator.last_successful_update.isoformat() if self.coordinator.last_successful_update else None
            ),
        }
