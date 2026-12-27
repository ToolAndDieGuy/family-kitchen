"""Shows picked dinners on the family calendar, by keeping a meal plan to-do list up to date.

One way only. The list is the one Family Hub's calendar reads: one item per meal, due
on its day, with the details as JSON in the description. The bridge changes and removes
only items it added itself, which it knows by their ID and by a mark in that JSON, and
leaves a day alone when someone already typed a meal there.
"""

from __future__ import annotations

from collections.abc import Callable
import json
import logging
from typing import Any

from homeassistant.components.todo import DOMAIN as TODO
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.start import async_at_started

from . import rules
from .const import DOMAIN
from .rules import Data
from .store import Kitchen

_LOGGER = logging.getLogger(__name__)
WAIT = 2.0


def _details(item: Data) -> Data:
    try:
        details = json.loads(item.get("description") or "{}")
    except ValueError:
        return {}
    return details if isinstance(details, dict) else {}


class CalendarBridge:
    """Keeps one list in step with the picked dinners."""

    def __init__(self, hass: HomeAssistant, kitchen: Kitchen, entity: str | None, row: int) -> None:
        """Initialize the bridge. Without an entity it only tidies up what was sent before."""
        self._hass = hass
        self._kitchen = kitchen
        self._entity = entity
        self._row = row
        self._last: str | None = None
        self._debouncer = Debouncer(hass, _LOGGER, cooldown=WAIT, immediate=False, function=self._async_sync)

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        """Begin once Home Assistant has started. Returns the function that stops it."""
        stops: list[Callable[[], None]] = [self._debouncer.async_shutdown]

        @callback
        def ask(*_: Any) -> None:
            self._debouncer.async_schedule_call()

        @callback
        def dinners_changed() -> None:
            # Ticking a grocery is also a change; only different dinners need sending.
            if not self._kitchen.closed and self._wanted() != self._last:
                ask()

        @callback
        def list_back(event: Event[EventStateChangedData]) -> None:
            old, new = event.data["old_state"], event.data["new_state"]
            if new and new.state != STATE_UNAVAILABLE and (old is None or old.state == STATE_UNAVAILABLE):
                ask()

        stops.append(self._kitchen.async_listen(dinners_changed))
        if self._entity:
            stops.append(async_track_state_change_event(self._hass, [self._entity], list_back))
        stops.append(async_at_started(self._hass, ask))

        @callback
        def stop() -> None:
            for each in stops:
                each()

        return stop

    def _dinners(self) -> dict[str, Data]:
        return rules.dinners_by_day(self._kitchen.data, self._kitchen.data["shopping_week"]) if self._entity else {}

    def _wanted(self) -> str:
        return json.dumps([self._kitchen.data["shopping_week"], self._dinners()], sort_keys=True)

    async def _async_items(self, entity: str) -> list[Data]:
        answer: Any = await self._hass.services.async_call(
            TODO, "get_items", {"entity_id": entity, "status": ["needs_action", "completed"]}, blocking=True, return_response=True
        )
        return list(answer[entity]["items"])

    async def _async_call(self, service: str, entity: str, data: Data) -> None:
        await self._hass.services.async_call(TODO, service, {"entity_id": entity, **data}, blocking=True)

    async def _async_sync(self) -> None:
        """Make the list match the picked dinners."""
        sent: Data = {"entity": None, "days": {}, **self._kitchen.data["calendar"]}
        status: Data = {"on": bool(self._entity), "taken": [], "error": None}
        wanted = self._wanted()
        try:
            if sent["entity"] and sent["entity"] != self._entity:
                await self._async_clear(sent)
                sent = {"entity": None, "days": {}}
            if self._entity:
                sent = await self._async_fill(self._entity, sent, status)
            self._last = wanted
        except (HomeAssistantError, KeyError, TypeError) as err:
            _LOGGER.warning("Picked dinners couldn't be sent to the calendar: %s", err)
            status["error"] = "Dinners couldn't be sent to the family calendar. They'll be sent again when it's back."
        self._kitchen.async_set_calendar(sent, status)

    async def _async_clear(self, sent: Data) -> None:
        """Take back everything sent to a list that is no longer used."""
        if self._hass.states.get(sent["entity"]) is None:
            return
        there = {item["uid"] for item in await self._async_items(sent["entity"])}
        if ours := [uid for uid in sent["days"].values() if uid in there]:
            await self._async_call("remove_item", sent["entity"], {"item": ours})

    async def _async_fill(self, entity: str, sent: Data, status: Data) -> Data:
        state = self._hass.states.get(entity)
        if state is None or state.state == STATE_UNAVAILABLE:
            raise HomeAssistantError(f"{entity} isn't available")
        items = await self._async_items(entity)
        known = set(sent["days"].values())
        ours: dict[str, Data] = {}
        spare: list[Data] = []
        others: dict[str, Data] = {}
        first = self._kitchen.data["shopping_week"]
        for item in items:
            day, details = str(item.get("due") or "")[:10], _details(item)
            if item["uid"] in known or details.get("source") == DOMAIN:
                if day in ours:
                    spare.append(item)
                else:
                    ours[day] = item
            elif int(details.get("block") or 0) == self._row:
                others[day] = item

        dinners = self._dinners()
        for day, item in ours.items():
            # Weeks that are over stay on the calendar as a record.
            if day >= first and (day not in dinners or day in others):
                spare.append(item)
        if spare:
            await self._async_call("remove_item", entity, {"item": [item["uid"] for item in spare]})
        for day, dinner in dinners.items():
            if day in others:
                status["taken"].append({"date": day, "title": others[day].get("summary")})
                continue
            details = {
                "description": dinner["about"], "link": "", "color": "", "block": self._row, "recur": None, "grocyRecipeId": None,
                "servings": dinner["servings"], "spanDays": 1, "additionalRecipes": [], "leftoverDates": [], "source": DOMAIN,
            }  # fmt: skip
            old = ours.get(day)
            if old is None:
                await self._async_call("add_item", entity, {"item": dinner["title"], "due_date": day, "description": json.dumps(details)})
            elif old.get("summary") != dinner["title"] or _details(old) != details:
                await self._async_call("update_item", entity, {"item": old["uid"], "rename": dinner["title"], "due_date": day, "description": json.dumps(details)})

        days = {}
        for item in await self._async_items(entity):
            if item["uid"] in known or _details(item).get("source") == DOMAIN:
                days[str(item.get("due") or "")[:10]] = item["uid"]
        return {"entity": entity, "days": days}
