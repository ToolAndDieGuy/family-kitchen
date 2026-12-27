"""Setup dialog for Family Kitchen."""

from __future__ import annotations

import secrets
from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import CODE_ALPHABET, CODE_LENGTH, CONF_CODE, DOMAIN, NAME


class FamilyKitchenConfigFlow(ConfigFlow, domain=DOMAIN):
    """One confirmation, nothing to fill in."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Confirm, then create the entry with a fresh connection code."""
        if user_input is None:
            return self.async_show_form(step_id="user")
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        return self.async_create_entry(title=NAME, data={CONF_CODE: code})
