"""Config flow for Israel School Vacations."""

from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig

from .const import DOMAIN


class IsraelSchoolVacationsConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Set up the Ministry of Education calendar."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Add the single Israeli public-school calendar."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(title="Israel School Vacations", data={})
        return self.async_show_form(step_id="user")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ReaderOptionsFlow()


class ReaderOptionsFlow(config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required("reader", default=options.get("reader", "pinned")): SelectSelector(
                        SelectSelectorConfig(options=["pinned", "automatic"], translation_key="reader")
                    ),
                    vol.Required("school_week", default=options.get("school_week", "six")): SelectSelector(
                        SelectSelectorConfig(options=["five", "six"], translation_key="school_week")
                    ),
                }
            ),
        )
