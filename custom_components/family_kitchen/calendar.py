"""The picked dinners as a calendar."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import products, rules
from .data import FamilyKitchenConfigEntry
from .entity import KitchenEntity

LASTS = timedelta(hours=1)


async def async_setup_entry(hass: HomeAssistant, entry: FamilyKitchenConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the calendar."""
    async_add_entities([DinnerCalendar(entry)])


class DinnerCalendar(KitchenEntity, CalendarEntity):
    """What's for dinner, at dinner time."""

    _attr_translation_key = "dinners"

    def _events(self) -> list[CalendarEvent]:
        data = self.kitchen.data
        at = time.fromisoformat(products.setting(data, "dinner_time"))
        first = min((meal["week"] for meal in data["meals"].values()), default=data["shopping_week"])
        out = []
        for day, dinner in sorted(rules.dinners_by_day(data, first).items()):
            start = datetime.combine(date.fromisoformat(day), at, dt_util.get_default_time_zone())
            out.append(CalendarEvent(start=start, end=start + LASTS, summary=dinner["title"], description=dinner["about"] or None, uid=f"family_kitchen_{day}"))
        return out

    @property
    def event(self) -> CalendarEvent | None:
        """Return the dinner that is on now, or the next one."""
        now = dt_util.now()
        return next((event for event in self._events() if event.end_datetime_local > now), None)

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        """Return the dinners between two times."""
        return [event for event in self._events() if event.start_datetime_local < end_date and event.end_datetime_local > start_date]
