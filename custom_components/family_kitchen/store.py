"""The kitchen's saved data and every change that can be made to it."""

from __future__ import annotations

from collections.abc import Callable
import copy
import math
from typing import Any
import uuid

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import rules
from .const import DOMAIN
from .rules import Data

STORAGE_VERSION = 1
SAVE_DELAY = 1
IMPORT_FORMAT = "family_kitchen"
TEXT_FORMAT = "family_kitchen_text"
TEXT_FIELDS = ("written", "steps", "notes")

RECIPE_FIELDS = {
    "id", "name", "servings", "batch", "effort", "tier", "meal_types", "protein", "total_time", "source",
    "source_link", "pairs_with", "nutrition", "notion_url", "lines", "about", "written", "steps", "notes",
}  # fmt: skip
INGREDIENT_FIELDS = {
    "id", "name", "category", "unit", "package", "package_size", "on_hand", "had", "have_it", "staple",
    "size_checked", "keeps", "price", "notes",
}  # fmt: skip
MEAL_FIELDS = {
    "id", "week", "day", "slot", "type", "title", "recipe", "servings", "already_bought", "carried", "cooked",
    "rating", "why", "added", "option", "moved_to",
}  # fmt: skip


class KitchenError(HomeAssistantError):
    """Something the person can fix. The text is shown to them."""


def _empty(week: str) -> Data:
    return {"recipes": {}, "ingredients": {}, "meals": {}, "approvals": {}, "shopping_week": week}


def _new_id() -> str:
    return uuid.uuid4().hex


class Kitchen:
    """Holds the data, applies changes, saves them and tells open pages."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the kitchen."""
        self._store: Store[Data] = Store(hass, STORAGE_VERSION, DOMAIN, private=True)
        self.data: Data = _empty(self.this_week())
        self._listeners: list[Callable[[], None]] = []
        self._warnings: dict[str, list[Data]] | None = None
        self.closed = False

    @staticmethod
    def this_week() -> str:
        """The Monday of the current week, in the house's time zone."""
        return rules.monday(dt_util.now().date())

    async def async_load(self) -> None:
        """Read the saved data."""
        if saved := await self._store.async_load():
            self.data = {**_empty(self.this_week()), **saved}

    async def async_close(self) -> None:
        """Write any waiting change, and tell open pages to ask again."""
        await self._store.async_save(self.data)
        self.closed = True
        for listener in list(self._listeners):
            listener()

    async def async_delete(self) -> None:
        """Remove the saved data."""
        await self._store.async_remove()

    @callback
    def async_listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call the listener after every change."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def _changed(self, recipes: bool = False) -> None:
        if recipes:
            self._warnings = None
        self._store.async_delay_save(lambda: self.data, SAVE_DELAY)
        for listener in list(self._listeners):
            listener()

    @property
    def warnings(self) -> dict[str, list[Data]]:
        """Recipe amounts worth a second look (kept until a recipe or ingredient changes)."""
        if self._warnings is None:
            self._warnings = rules.amount_warnings(self.data)
        return self._warnings

    # What the pages show

    def overview(self, week: str | None = None) -> Data:
        """Everything the three pages need for one week."""
        week = week or self.data["shopping_week"]
        current = rules.shopping_list(self.data, week)
        approval = self.data["approvals"].get(week)
        past = rules.history(self.data)
        warnings = self.warnings
        return {
            "week": week,
            "shopping_week": self.data["shopping_week"],
            "calendar_week": self.this_week(),
            "today": dt_util.now().date().isoformat(),
            "meals": [
                {**meal, "effort": self.data["recipes"].get(meal.get("recipe") or "", {}).get("effort"), "makes": rules.servings_to_make(meal, self.data["recipes"].get(meal.get("recipe") or ""))}
                for meal in sorted(self.data["meals"].values(), key=rules.meal_order)
                if meal["week"] == week
            ],
            "list": current,
            "approval": approval and {
                "by": approval["by"],
                "at": approval["at"],
                "changes": rules.changes(approval["list"], current),
            },
            "recipes": [
                {
                    **{key: recipe.get(key) for key in ("id", "name", "servings", "effort", "tier", "meal_types", "protein", "total_time")},
                    "items": sorted({self.data["ingredients"][line["ingredient"]]["name"] for line in recipe["lines"] if line.get("ingredient") in self.data["ingredients"]}),
                    "warnings": len(warnings.get(recipe["id"], [])),
                    "history": past.get(recipe["id"]),
                }
                for recipe in sorted(self.data["recipes"].values(), key=lambda recipe: recipe["name"].lower())
            ],
        }  # fmt: skip

    def recipe(self, recipe_id: str) -> Data:
        """One recipe in full."""
        recipe = self._recipe(recipe_id)
        lines = []
        for line in recipe["lines"]:
            item = self.data["ingredients"].get(line.get("ingredient") or "", {})
            lines.append({**line, "name": item.get("name"), "unit": item.get("unit"), "staple": item.get("staple")})
        return {**recipe, "lines": lines, "warnings": self.warnings.get(recipe_id, []), "history": rules.history(self.data).get(recipe_id)}

    def _recipe(self, recipe_id: str) -> Data:
        if (recipe := self.data["recipes"].get(recipe_id)) is None:
            raise KitchenError("That recipe is no longer here.")
        return recipe

    def _meal(self, meal_id: str) -> Data:
        if (meal := self.data["meals"].get(meal_id)) is None:
            raise KitchenError("That dinner was changed on another screen. Try again.")
        if meal.get("moved_to"):
            raise KitchenError("That dinner has already moved to the next week.")
        return meal

    # Dinners

    @callback
    def meal(self, meal_id: str, action: str, value: Any = None) -> None:
        """Change one dinner."""
        meal = self._meal(meal_id)
        if action == "confirm":
            rules.confirm(self.data, meal_id)
        elif action == "put_back":
            if meal.get("added"):
                del self.data["meals"][meal_id]
            else:
                rules.put_back(self.data, meal)
        elif action == "carry_over":
            if meal["slot"] != rules.CONFIRMED or meal["type"] == rules.LEFTOVERS:
                raise KitchenError("Only a dinner you picked can be carried over.")
            meal["slot"] = rules.CARRY
        elif action == "servings":
            meal["servings"] = _positive(value, "Servings") if value is not None else None
        elif action == "cooked":
            meal["cooked"] = bool(value)
        elif action == "rate":
            if value is not None and value not in rules.RATINGS:
                raise KitchenError("That isn't one of the ratings.")
            meal["rating"] = value
        elif action == "move":
            if value not in rules.DAYS:
                raise KitchenError("That isn't a day of the week.")
            meal["day"] = value
        self._changed()

    @callback
    def add_meal(self, week: str, day: str, recipe_id: str | None) -> str:
        """Put a recipe on a day as a picked dinner, or a leftovers night when there is no recipe."""
        recipe = self._recipe(recipe_id) if recipe_id else None
        key = _new_id()
        self.data["meals"][key] = {
            "id": key, "week": week, "day": day, "slot": rules.CONFIRMED, "added": bool(recipe),
            "type": "Cook" if recipe else rules.LEFTOVERS, "title": recipe["name"] if recipe else "Leftovers",
            "recipe": recipe_id, "servings": None, "already_bought": False, "cooked": False, "rating": None, "why": None,
        }  # fmt: skip
        if recipe is None:
            # Leftovers replace the picked dinner. A recipe is added beside it.
            rules.confirm(self.data, key)
        self._changed()
        return key

    @callback
    def start_week(self, week: str) -> list[str]:
        """Move on to a week."""
        try:
            moved = rules.start_week(self.data, week, _new_id)
        except ValueError as err:
            raise KitchenError(str(err)) from err
        self._changed()
        return moved

    # The list

    @callback
    def ingredient(self, ingredient_id: str, changes: Data) -> None:
        """Change what is in the house, or what the store sells."""
        if (item := self.data["ingredients"].get(ingredient_id)) is None:
            raise KitchenError("That ingredient is no longer here.")
        if changes.get("package_size") is not None:
            size = changes["package_size"] = _positive(changes["package_size"], "Package size")
            if size != item.get("package_size") and "package" not in changes:
                # The old label ("5 oz bag") would now send someone home with the wrong size.
                unit = "" if item.get("unit") == "count" else f" {item.get('unit')}"
                changes["package"] = f"package of {size:g}{unit}"
        if changes.get("on_hand") is not None and not (math.isfinite(changes["on_hand"]) and changes["on_hand"] >= 0):
            raise KitchenError("The amount on hand can't be less than nothing.")
        item.update(changes)
        self._changed()

    @callback
    def approve(self, week: str, seen: str, by: str) -> None:
        """Freeze the list, only if it is still the one the person was looking at."""
        current = rules.shopping_list(self.data, week)
        if current["problems"]:
            raise KitchenError("Fix the problems on the list first.")
        if current["fingerprint"] != seen:
            raise KitchenError("The list changed while you were looking. Check it again, then approve.")
        if not current["buy"]:
            raise KitchenError("There is nothing to buy.")
        self.data["approvals"][week] = {"by": by, "at": dt_util.utcnow().isoformat(), "list": copy.deepcopy(current)}
        self._changed()

    @callback
    def withdraw(self, week: str) -> None:
        """Take an approval back."""
        self.data["approvals"].pop(week, None)
        self._changed()

    # Recipes

    @callback
    def edit_recipe(self, recipe_id: str, changes: Data) -> None:
        """Change a recipe's servings, batch or tier."""
        recipe = self._recipe(recipe_id)
        if "servings" in changes:
            changes["servings"] = _positive(changes["servings"], "Servings")
        recipe.update(changes)
        self._changed(recipes=True)

    @callback
    def edit_line(self, recipe_id: str, index: int, qty: float | None, checked: bool | None) -> None:
        """Correct one shopping amount, or say it is right as it is."""
        lines = self._recipe(recipe_id)["lines"]
        if not 0 <= index < len(lines):
            raise KitchenError("That ingredient line is no longer here.")
        if qty is not None:
            lines[index]["qty"] = _positive(qty, "The amount")
            lines[index]["checked"] = True
        if checked is not None:
            lines[index]["checked"] = checked
        self._changed(recipes=True)

    # In and out

    @callback
    def import_file(self, incoming: Data, replace: bool) -> dict[str, int]:
        """Load a kitchen file, or add recipe text from one. All of it or none of it."""
        if incoming.get("format") == TEXT_FORMAT:
            return self._add_text(incoming)
        if self.data["recipes"] and not replace:
            raise KitchenError("There are recipes here already.")
        fresh = _read_file(incoming, self.this_week())
        self.data = fresh
        self._changed(recipes=True)
        return {key: len(fresh[key]) for key in ("recipes", "ingredients", "meals")}

    @callback
    def _add_text(self, incoming: Data) -> dict[str, int]:
        """Add steps, notes and the full ingredient wording to recipes that are already here.

        Shopping amounts, servings, dinners and approvals are never touched.
        """
        if incoming.get("version") != 1 or not isinstance(incoming.get("recipes"), list):
            raise KitchenError("That recipe text file can't be read.")
        updates: dict[str, Data] = {}
        for entry in incoming["recipes"]:
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
                raise KitchenError("That recipe text file can't be read. Nothing was changed.")
            text = {key: entry.get(key) or [] for key in TEXT_FIELDS}
            about = entry.get("about")
            if not (about is None or isinstance(about, str)) or not all(
                isinstance(lines, list) and all(isinstance(line, str) for line in lines) for lines in text.values()
            ):
                raise KitchenError("That recipe text file can't be read. Nothing was changed.")
            if entry["id"] in self.data["recipes"]:
                updates[entry["id"]] = {**text, "about": about}
        if not updates:
            raise KitchenError("None of the recipes in that file are here.")
        for recipe_id, text in updates.items():
            self.data["recipes"][recipe_id].update(text)
        self._changed()
        return {"text": len(updates)}

    def export_file(self) -> Data:
        """The whole kitchen as one file that can be loaded again."""
        return {
            "format": IMPORT_FORMAT,
            "version": 1,
            "shopping_week": self.data["shopping_week"],
            "ingredients": list(self.data["ingredients"].values()),
            "recipes": list(self.data["recipes"].values()),
            "meals": list(self.data["meals"].values()),
            "approvals": self.data["approvals"],
        }


def _positive(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise KitchenError(f"{what} must be more than zero.")
    return value


def _number(value: Any, what: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise KitchenError(f"{what} isn't a usable number.")
    return value


def _read_file(incoming: Data, week: str) -> Data:
    """Check a kitchen file and turn it into the stored shape."""
    if not isinstance(incoming, dict) or incoming.get("format") != IMPORT_FORMAT or incoming.get("version") != 1:
        raise KitchenError("That isn't a Family Kitchen file.")
    try:
        fresh = _empty(incoming.get("shopping_week") or week)
        for item in incoming["ingredients"]:
            clean = {key: value for key, value in item.items() if key in INGREDIENT_FIELDS}
            for key in ("package_size", "on_hand"):
                clean[key] = _number(item.get(key), f"{item['name']}: {key.replace('_', ' ')}")
            fresh["ingredients"][str(item["id"])] = clean
        for recipe in incoming["recipes"]:
            clean = {key: value for key, value in recipe.items() if key in RECIPE_FIELDS}
            clean["servings"] = _number(recipe.get("servings"), f"{recipe['name']}: servings")
            clean["written"] = [str(line) for line in recipe.get("written") or []]
            clean["steps"] = [str(step) for step in recipe.get("steps") or []]
            clean["notes"] = [str(note) for note in recipe.get("notes") or []]
            clean["lines"] = []
            for line in recipe["lines"]:
                if line["ingredient"] is not None and line["ingredient"] not in fresh["ingredients"]:
                    raise KitchenError(f"{recipe['name']} uses an ingredient that isn't in the file.")
                clean["lines"].append(
                    {
                        "ingredient": line["ingredient"],
                        "qty": _number(line.get("qty"), f"{recipe['name']}: {line.get('as_written')}"),
                        "as_written": line.get("as_written"),
                        "checked": bool(line.get("checked")),
                    }
                )
            fresh["recipes"][str(recipe["id"])] = clean
        for meal in incoming.get("meals", []):
            if meal["day"] not in rules.DAYS or meal["slot"] not in rules.SLOTS:
                raise KitchenError(f"{meal['title']} has a day or place that isn't known.")
            if meal.get("recipe") and meal["recipe"] not in fresh["recipes"]:
                raise KitchenError(f"{meal['title']} points to a recipe that isn't in the file.")
            fresh["meals"][str(meal["id"])] = {key: value for key, value in meal.items() if key in MEAL_FIELDS}
        fresh["approvals"] = dict(incoming.get("approvals") or {})
    except (KeyError, TypeError, AttributeError) as err:
        raise KitchenError(f"The file is missing something it needs ({err}). Nothing was changed.") from err
    return fresh
