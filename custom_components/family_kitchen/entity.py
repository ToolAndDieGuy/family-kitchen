"""What every Family Kitchen entity shares."""

from __future__ import annotations

from datetime import datetime

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.event import async_track_time_change

from .const import DOMAIN, NAME
from .data import FamilyKitchenConfigEntry
from .store import Kitchen


def device(entry: FamilyKitchenConfigEntry) -> DeviceInfo:
    """The one device everything belongs to."""
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE)


class KitchenEntity(Entity):
    """Something that follows the kitchen, and the date."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: FamilyKitchenConfigEntry) -> None:
        """Initialize the entity."""
        self.kitchen: Kitchen = entry.runtime_data.kitchen
        self._attr_unique_id = f"{entry.entry_id}_{self.translation_key}"
        self._attr_device_info = device(entry)

    async def async_added_to_hass(self) -> None:
        """Update after every change, and when a new day begins."""

        @callback
        def changed() -> None:
            if not self.kitchen.closed:
                self.async_write_ha_state()

        @callback
        def new_day(_: datetime) -> None:
            changed()

        self.async_on_remove(self.kitchen.async_listen(changed))
        self.async_on_remove(async_track_time_change(self.hass, new_day, hour=0, minute=0, second=1))
