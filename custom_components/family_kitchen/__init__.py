"""Family Kitchen: recipes, the week's dinners and the shopping list."""

from __future__ import annotations

import hashlib
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url, async_register_built_in_panel, async_remove_panel, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, llm
from homeassistant.helpers.typing import ConfigType
from homeassistant.util.hass_dict import HassKey

from . import actions, websocket_api
from .calendar_bridge import CalendarBridge
from .const import CONF_AI_CHANGES, CONF_CALENDAR, CONF_CODE, CONF_MEAL_ROW, DEFAULT_MEAL_ROW, DOMAIN
from .data import ConnectionLog, FamilyKitchenConfigEntry, Runtime
from .llm_api import FamilyKitchenAPI
from .store import Kitchen

PLATFORMS = [Platform.CALENDAR, Platform.EVENT, Platform.SENSOR, Platform.TODO]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PAGES = Path(__file__).parent / "frontend"
DATA_SERVED: HassKey[list[str]] = HassKey(f"{DOMAIN}_served")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the pages and register what they can ask for."""
    await _async_serve_pages(hass)
    websocket_api.async_register(hass)
    actions.async_register(hass)
    return True


async def _async_serve_pages(hass: HomeAssistant) -> str:
    """Serve the pages at an address that changes with the files, so browsers never keep an old one.

    Called again on every reload: new pages then need no restart of Home Assistant.
    """
    def fingerprint() -> str:
        return hashlib.sha256(b"".join(file.read_bytes() for file in sorted(PAGES.glob("*.js")))).hexdigest()[:10]

    url = f"/family_kitchen_static/{await hass.async_add_executor_job(fingerprint)}"
    served: list[str] = hass.data.setdefault(DATA_SERVED, [])
    if served and served[-1] == url:
        return url
    if url not in served:
        await hass.http.async_register_static_paths([StaticPathConfig(url, str(PAGES), True)])
    if served:
        remove_extra_js_url(hass, f"{served[-1]}/family-kitchen.js")
        # An address can only be registered once, so one that comes back is moved to the end instead.
        if url in served:
            served.remove(url)
    served.append(url)
    add_extra_js_url(hass, f"{url}/family-kitchen.js")
    return url


async def async_setup_entry(hass: HomeAssistant, entry: FamilyKitchenConfigEntry) -> bool:
    """Load the kitchen, register the tool set and add the sensors."""
    pages = await _async_serve_pages(hass)
    kitchen = Kitchen(hass)
    await kitchen.async_load()
    log = ConnectionLog(code=entry.data[CONF_CODE])
    entry.runtime_data = Runtime(kitchen, log)
    entry.async_on_unload(llm.async_register_api(hass, FamilyKitchenAPI(hass, log, kitchen, entry.options.get(CONF_AI_CHANGES, False))))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    bridge = CalendarBridge(hass, kitchen, entry.options.get(CONF_CALENDAR), int(entry.options.get(CONF_MEAL_ROW, DEFAULT_MEAL_ROW)) - 1)
    entry.async_on_unload(bridge.async_start())
    # Put in place of the old one, so a wall screen that shows it isn't blanked by a reload.
    async_register_built_in_panel(
        hass, "custom", sidebar_title="Family Kitchen", sidebar_icon="mdi:silverware-fork-knife", frontend_url_path=DOMAIN, update=True,
        config={"_panel_custom": {
            "name": "family-kitchen-panel", "module_url": f"{pages}/app.js", "embed_iframe": False, "trust_external": False, "handle_safe_area": True,
        }},
    )  # fmt: skip
    entry.async_on_unload(entry.add_update_listener(_async_options_changed))
    return True


async def _async_options_changed(hass: HomeAssistant, entry: FamilyKitchenConfigEntry) -> None:
    """Start over with the new choices."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: FamilyKitchenConfigEntry) -> bool:
    """Save and remove the sensors; the tool set is removed by its unload callback."""
    await entry.runtime_data.kitchen.async_close()
    if entry.disabled_by:
        async_remove_panel(hass, DOMAIN, warn_if_unknown=False)
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: FamilyKitchenConfigEntry) -> None:
    """Delete the saved recipes and plans with the integration."""
    async_remove_panel(hass, DOMAIN, warn_if_unknown=False)
    await Kitchen(hass).async_delete()
