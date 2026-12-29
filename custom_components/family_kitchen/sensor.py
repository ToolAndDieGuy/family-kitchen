"""Sensors: tonight's and tomorrow's dinner, what the week costs, and whether an AI app has reached the kitchen."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import products, quantity, rules
from .data import ConnectionLog, FamilyKitchenConfigEntry
from .entity import KitchenEntity, device
from .rules import Data

NOTHING = "Nothing planned"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FamilyKitchenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    async_add_entities([
        DinnerSensor(entry, "tonight", 0), DinnerSensor(entry, "tomorrow", 1), StartBySensor(entry), CostSensor(entry),
        CountSensor(entry, "prices_to_look_up", lambda data, item, today: products.why_research(data, item, today) is not None),
        CountSensor(entry, "brands_to_choose", _to_choose), ConnectionCodeSensor(entry), LastReadSensor(entry),
    ])  # fmt: skip


def _to_choose(data: Data, item: Data, today: str) -> bool:
    """Whether the family asked for the name brands, and they have been found."""
    return bool(item.get("brand_to_choose")) and products.why_research(data, item, today) is None


def _day(ahead: int) -> date:
    return dt_util.now().date() + timedelta(days=ahead)


def _start_by(data: Data, day: date) -> datetime | None:
    """When to start cooking to eat at dinner time. Not known without the recipe's own time."""
    longest = max((quantity.minutes((data["recipes"].get(meal.get("recipe") or "") or {}).get("total_time")) or 0 for meal in rules.dinners_on(data, day.isoformat()) if not meal.get("cooked")), default=0)
    if not longest:
        return None
    ready = datetime.combine(day, time.fromisoformat(products.setting(data, "dinner_time")), dt_util.get_default_time_zone())
    return ready - timedelta(minutes=longest)


class DinnerSensor(KitchenEntity, SensorEntity):
    """What's for dinner on one day."""

    def __init__(self, entry: FamilyKitchenConfigEntry, key: str, ahead: int) -> None:
        """Initialize the sensor."""
        self._attr_translation_key = key
        self._ahead = ahead
        super().__init__(entry)

    def _dinners(self) -> list[Data]:
        return rules.dinners_on(self.kitchen.data, _day(self._ahead).isoformat())

    @property
    def native_value(self) -> str:
        """Return the dinner, or the dinners."""
        return " + ".join(rules.name_of(self.kitchen.data, meal) for meal in self._dinners())[:255] or NOTHING

    @property
    def entity_picture(self) -> str | None:
        """Return the photo of the first one that has one."""
        for meal in self._dinners():
            if photo := (self.kitchen.data["recipes"].get(meal.get("recipe") or "") or {}).get("photo"):
                return f"/api/image/serve/{photo}/512x512"
        return None

    @property
    def extra_state_attributes(self) -> Data:
        """Return what an automation or a card needs to know about it."""
        data, day = self.kitchen.data, _day(self._ahead)
        dinners = []
        thaw: dict[str, str] = {}
        for meal in self._dinners():
            recipe = data["recipes"].get(meal.get("recipe") or "") or {}
            dinners.append(
                {
                    "id": meal["id"], "title": rules.name_of(data, meal), "effort": recipe.get("effort"), "time": recipe.get("total_time"),
                    "minutes": quantity.minutes(recipe.get("total_time")), "servings": rules.servings_to_make(meal, recipe or None, products.setting(data, "servings")),
                    "leftovers": meal["type"] == rules.LEFTOVERS, "cooked": bool(meal.get("cooked")), "rating": meal.get("rating"),
                }
            )  # fmt: skip
            thaw |= {item["name"]: f"{item['name']}, {quantity.plain(item['amount'])} {item['unit']}" for item in rules.thaw(data, meal)}
        start = _start_by(data, day)
        return {"date": day.isoformat(), "planned": bool(dinners), "dinners": dinners, "thaw": list(thaw.values()), "start_by": start.isoformat() if start else None}


class StartBySensor(KitchenEntity, SensorEntity):
    """When to start on tonight's dinner."""

    _attr_translation_key = "start_by"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        """Return the time to start."""
        return _start_by(self.kitchen.data, _day(0))


class CostSensor(KitchenEntity, SensorEntity):
    """What this week's list comes to at the regular prices on file."""

    _attr_translation_key = "week_cost"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 2

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the house's currency."""
        return self.hass.config.currency

    def _money(self) -> Data:
        data = self.kitchen.data
        return products.money(data, rules.shopping_list(data, data["shopping_week"])["buy"], self.kitchen.today())

    @property
    def native_value(self) -> float | None:
        """Return the total, once anything has a price."""
        money = self._money()
        return money["total"] if money["priced"] else None

    @property
    def extra_state_attributes(self) -> Data:
        """Return how far to trust it."""
        money = self._money()
        return {"week": self.kitchen.data["shopping_week"], "without_a_price": len(money["unpriced"]), "old_prices": len(money["stale"]), "oldest_price": money["oldest"]}


class CountSensor(KitchenEntity, SensorEntity):
    """How many ingredients are waiting for something."""

    def __init__(self, entry: FamilyKitchenConfigEntry, key: str, counts: Callable[[Data, Data, str], bool]) -> None:
        """Initialize the sensor."""
        self._attr_translation_key = key
        self._counts = counts
        super().__init__(entry)

    def _waiting(self) -> list[str]:
        data, today = self.kitchen.data, self.kitchen.today()
        used = {line.get("ingredient") for recipe in data["recipes"].values() for line in recipe["lines"]}
        return sorted(item["name"] for key, item in data["ingredients"].items() if key in used and self._counts(data, item, today))

    @property
    def native_value(self) -> int:
        """Return the number."""
        return len(self._waiting())

    @property
    def extra_state_attributes(self) -> Data:
        """Return the first few by name."""
        return {"ingredients": self._waiting()[:20]}


class _Base(SensorEntity):
    """Shared parts."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: FamilyKitchenConfigEntry) -> None:
        """Initialize the sensor."""
        self._log: ConnectionLog = entry.runtime_data.log
        self._attr_unique_id = f"{entry.entry_id}_{self.translation_key}"
        self._attr_device_info = device(entry)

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
