"""Setup dialog for Family Kitchen."""

from __future__ import annotations

import secrets
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)
import voluptuous as vol

from .const import CODE_ALPHABET, CODE_LENGTH, CONF_AI_CHANGES, CONF_CALENDAR, CONF_CODE, CONF_MEAL_ROW, DEFAULT_MEAL_ROW, DOMAIN, NAME


class FamilyKitchenConfigFlow(ConfigFlow, domain=DOMAIN):
    """One confirmation, nothing to fill in."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Confirm, then create the entry with a fresh connection code."""
        if user_input is None:
            return self.async_show_form(step_id="user")
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        return self.async_create_entry(title=NAME, data={CONF_CODE: code})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options dialog."""
        return FamilyKitchenOptions()


class FamilyKitchenOptions(OptionsFlow):
    """Where picked dinners are shown, and what AI apps may do."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the choices."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        now = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_CALENDAR, description={"suggested_value": now.get(CONF_CALENDAR)}): EntitySelector(EntitySelectorConfig(domain="todo")),
                    vol.Required(CONF_MEAL_ROW, default=now.get(CONF_MEAL_ROW, DEFAULT_MEAL_ROW)): NumberSelector(
                        NumberSelectorConfig(min=1, max=10, step=1, mode=NumberSelectorMode.BOX)
                    ),
                    vol.Required(CONF_AI_CHANGES, default=now.get(CONF_AI_CHANGES, False)): BooleanSelector(),
                }
            ),
        )
