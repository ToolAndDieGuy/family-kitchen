"""Family Kitchen: recipes, the week's dinners and the shopping list."""

from __future__ import annotations

import hashlib
from pathlib import Path

from homeassistant.components import panel_custom
from homeassistant.components.frontend import add_extra_js_url, async_remove_panel
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, llm
from homeassistant.helpers.typing import ConfigType
from homeassistant.util.hass_dict import HassKey

from . import websocket_api
from .calendar_bridge import CalendarBridge
from .const import CONF_AI_CHANGES, CONF_CALENDAR, CONF_CODE, CONF_MEAL_ROW, DEFAULT_MEAL_ROW, DOMAIN
from .data import ConnectionLog, FamilyKitchenConfigEntry, Runtime
from .llm_api import FamilyKitchenAPI
from .store import Kitchen

PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PAGES = Path(__file__).parent / "frontend"
DATA_URL: HassKey[str] = HassKey(f"{DOMAIN}_url")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the pages and register what they can ask for."""
    def fingerprint() -> str:
        return hashlib.sha256(b"".join(file.read_bytes() for file in sorted(PAGES.glob("*.js")))).hexdigest()[:10]

    # The address changes with the files, so browsers never keep an old one.
    hass.data[DATA_URL] = url = f"/family_kitchen_static/{await hass.async_add_executor_job(fingerprint)}"
    await hass.http.async_register_static_paths([StaticPathConfig(url, str(PAGES), True)])
    add_extra_js_url(hass, f"{url}/family-kitchen.js")
    websocket_api.async_register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FamilyKitchenConfigEntry) -> bool:
    """Load the kitchen, register the tool set and add the sensors."""
    kitchen = Kitchen(hass)
    await kitchen.async_load()
    log = ConnectionLog(code=entry.data[CONF_CODE])
    entry.runtime_data = Runtime(kitchen, log)
    entry.async_on_unload(llm.async_register_api(hass, FamilyKitchenAPI(hass, log, kitchen, entry.options.get(CONF_AI_CHANGES, False))))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    bridge = CalendarBridge(hass, kitchen, entry.options.get(CONF_CALENDAR), int(entry.options.get(CONF_MEAL_ROW, DEFAULT_MEAL_ROW)) - 1)
    entry.async_on_unload(bridge.async_start())
    await panel_custom.async_register_panel(
        hass, DOMAIN, "family-kitchen-panel", sidebar_title="Family Kitchen", sidebar_icon="mdi:silverware-fork-knife",
        module_url=f"{hass.data[DATA_URL]}/app.js",
    )  # fmt: skip
    entry.async_on_unload(lambda: async_remove_panel(hass, DOMAIN))
    entry.async_on_unload(entry.add_update_listener(_async_options_changed))
    return True


async def _async_options_changed(hass: HomeAssistant, entry: FamilyKitchenConfigEntry) -> None:
    """Start over with the new choices."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: FamilyKitchenConfigEntry) -> bool:
    """Save and remove the sensors; the tool set is removed by its unload callback."""
    await entry.runtime_data.kitchen.async_close()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: FamilyKitchenConfigEntry) -> None:
    """Delete the saved recipes and plans with the integration."""
    await Kitchen(hass).async_delete()
