"""Runtime data for Family Kitchen."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .store import Kitchen


@dataclass
class ConnectionLog:
    """The connection code and the last time an AI app read it."""

    code: str
    last_read: datetime | None = None
    last_user: str | None = None
    reads: int = 0
    _listeners: list[Callable[[], None]] = field(default_factory=list)

    @callback
    def async_record_read(self, user: str | None) -> None:
        """Note a read and tell the sensors."""
        self.last_read = dt_util.utcnow()
        self.last_user = user
        self.reads += 1
        for listener in list(self._listeners):
            listener()

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call the listener after each read, until the returned function is called."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)


@dataclass
class Runtime:
    """What the running integration holds."""

    kitchen: Kitchen
    log: ConnectionLog


type FamilyKitchenConfigEntry = ConfigEntry[Runtime]
