"""Family Kitchen: recipes, the week's dinners and the shopping list."""

from __future__ import annotations

import hashlib
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, llm
from homeassistant.helpers.typing import ConfigType

from . import websocket_api
from .calendar_bridge import CalendarBridge
from .const import CONF_AI_CHANGES, CONF_CALENDAR, CONF_CODE, CONF_MEAL_ROW, DEFAULT_MEAL_ROW, DOMAIN
from .data import ConnectionLog, FamilyKitchenConfigEntry, Runtime
from .llm_api import FamilyKitchenAPI
from .store import Kitchen

PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
CARDS = Path(__file__).parent / "frontend" / "family-kitchen.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the pages and register what they can ask for."""
    digest = hashlib.sha256(await hass.async_add_executor_job(CARDS.read_bytes)).hexdigest()[:10]
    # The address changes with the file, so browsers never keep an old one.
    url = f"/family_kitchen_static/{digest}/family-kitchen.js"
    await hass.http.async_register_static_paths([StaticPathConfig(url, str(CARDS), True)])
    add_extra_js_url(hass, url)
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
