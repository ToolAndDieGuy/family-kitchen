"""Sensors that show whether an AI app has reached Family Kitchen."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, NAME
from .data import ConnectionLog, FamilyKitchenConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FamilyKitchenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    async_add_entities([ConnectionCodeSensor(entry), LastReadSensor(entry)])


class _Base(SensorEntity):
    """Shared parts."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: FamilyKitchenConfigEntry) -> None:
        """Initialize the sensor."""
        self._log: ConnectionLog = entry.runtime_data.log
        self._attr_unique_id = f"{entry.entry_id}_{self.translation_key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Update after each read."""
        self.async_on_remove(self._log.async_add_listener(self.async_write_ha_state))


class ConnectionCodeSensor(_Base):
    """The code an AI app should report back."""

    _attr_translation_key = "connection_code"

    @property
    def native_value(self) -> str:
        """Return the code."""
        return self._log.code


class LastReadSensor(_Base):
    """When an AI app last read the code. Unknown after a restart."""

    _attr_translation_key = "last_read"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        """Return the time of the last read."""
        return self._log.last_read

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return who read it and how many times since the last restart."""
        return {"signed_in_as": self._log.last_user, "reads": self._log.reads}
