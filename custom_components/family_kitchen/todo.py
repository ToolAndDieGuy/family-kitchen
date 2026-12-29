"""The week's groceries as a to-do list, to read on a phone or a card. The list itself is changed in Family Kitchen."""

from __future__ import annotations

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import rules
from .data import FamilyKitchenConfigEntry
from .entity import KitchenEntity


async def async_setup_entry(hass: HomeAssistant, entry: FamilyKitchenConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the list."""
    async_add_entities([GroceriesList(entry)])


class GroceriesList(KitchenEntity, TodoListEntity):
    """What to buy this week. Things that are already in the house show as done."""

    _attr_translation_key = "groceries"

    @property
    def todo_items(self) -> list[TodoItem]:
        """Return the list, in the order of the store's aisles."""
        now = rules.shopping_list(self.kitchen.data, self.kitchen.data["shopping_week"])
        return [
            *(
                TodoItem(uid=line["ingredient"], summary=f"{line['name']}, {rules.asked(line)}", status=TodoItemStatus.NEEDS_ACTION, description=line["category"])
                for line in now["buy"]
            ),
            *(TodoItem(uid=line["ingredient"], summary=line["name"], status=TodoItemStatus.COMPLETED) for line in now["have"]),
        ]
