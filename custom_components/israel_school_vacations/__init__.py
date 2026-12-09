"""Israel school vacation calendar from Ministry of Education circulars."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import IsraelSchoolVacationsCoordinator
from .discovery import AutomaticCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up the integration from the official Ministry calendar."""
    if entry.options.get("reader") == "automatic":
        coordinator = AutomaticCoordinator(hass, entry.entry_id, entry.options.get("school_week", "six"))
    else:
        coordinator = IsraelSchoolVacationsCoordinator(hass, entry.entry_id)
    await coordinator.async_load_cache()
    await coordinator.async_refresh()

    hass.data.setdefault(entry.domain, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the integration."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    hass.data[entry.domain].pop(entry.entry_id)
    return True
