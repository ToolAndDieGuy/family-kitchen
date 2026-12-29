"""Tells automations when something happens in the kitchen."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .data import FamilyKitchenConfigEntry
from .entity import device
from .rules import Data

WHAT = ["dinner_picked", "dinner_cooked", "list_approved", "cart_reported", "prices_recorded", "week_started"]


async def async_setup_entry(hass: HomeAssistant, entry: FamilyKitchenConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the event."""
    async_add_entities([ActivityEvent(entry)])


class ActivityEvent(EventEntity):
    """The last thing that happened."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "activity"
    _attr_event_types = WHAT

    def __init__(self, entry: FamilyKitchenConfigEntry) -> None:
        """Initialize the event."""
        self._kitchen = entry.runtime_data.kitchen
        self._attr_unique_id = f"{entry.entry_id}_activity"
        self._attr_device_info = device(entry)

    async def async_added_to_hass(self) -> None:
        """Listen to the kitchen."""

        @callback
        def happened(what: str, about: Data) -> None:
            self._trigger_event(what, about)
            self.async_write_ha_state()

        self.async_on_remove(self._kitchen.async_watch(happened))
