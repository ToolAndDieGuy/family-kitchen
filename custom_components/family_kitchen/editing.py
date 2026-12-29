"""What a person can change on a recipe or an ingredient, field by field.

Every change can be taken back once, straight after it's made. Changing the
wording of an ingredient also moves what is bought for it, or asks about it, so
the recipe and the shopping list can't drift apart without anyone noticing.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import copy
import math
from typing import Any
import uuid

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from . import photos, products, quantity, rules
from .store import Kitchen, KitchenError

type Data = dict[str, Any]

UNDO_KEPT = 40
TRASH_KEPT = 30
TEXT_LISTS = ("steps", "notes")
NUTRITION = ("calories", "protein", "carbs", "fat")


def _tidy(text: str | None) -> str | None:
    return " ".join(text.split()) or None if text else None


class Editor:
    """Changes people make on the pages."""

    def __init__(self, kitchen: Kitchen) -> None:
        """Work on this kitchen."""
        self.kitchen = kitchen
        self.data = kitchen.data

    # Taking a change back

    @contextmanager
    def _undoable(self, recipe_ids: list[str]) -> Iterator[Data]:
        """Remember these recipes as they are, and hand out a ticket for putting them back."""
        recipes = self.data["recipes"]
        before = {key: copy.deepcopy(self.kitchen._recipe(key)) for key in recipe_ids}
        answer: Data = {"undo": None}
        try:
            yield answer
        except Exception:
            recipes.update(before)
            raise
        changed: Data = {}
        for key, old in before.items():
            new = recipes[key]
            fields = [field for field in {**old, **new} if old.get(field) != new.get(field) and field != "review"]
            if fields:
                changed[key] = {"before": {field: old.get(field) for field in fields}, "after": {field: copy.deepcopy(new.get(field)) for field in fields}, "review": old.get("review")}
                if review := new.get("review"):
                    # An AI app's change can still be undone, but not over something a person typed.
                    for field in fields:
                        review["before"].pop(field, None)
        if changed:
            answer["undo"] = uuid.uuid4().hex
            self.kitchen.undo[answer["undo"]] = changed
            self._forget_old_tickets()
            self.kitchen.changed(recipes=True)

    def _forget_old_tickets(self) -> None:
        while len(self.kitchen.undo) > UNDO_KEPT:
            self.kitchen.undo.pop(next(iter(self.kitchen.undo)))

    @callback
    def undo(self, ticket: str) -> None:
        """Put a change back, unless something else has changed there since."""
        if (changed := self.kitchen.undo.get(ticket)) is None:
            raise KitchenError("That change can't be undone any more.")
        if "meals" in changed:
            self._undo_place(ticket, changed["meals"])
            return
        for key, what in changed.items():
            recipe = self.kitchen._recipe(key)
            if any(recipe.get(field) != value for field, value in what["after"].items()):
                raise KitchenError(f"{recipe['name']} was changed again since. Nothing was undone.")
        for key, what in changed.items():
            recipe = self.data["recipes"][key]
            recipe.update(copy.deepcopy(what["before"]))
            if recipe.get("review") and what["review"]:
                recipe["review"] = what["review"]
        del self.kitchen.undo[ticket]
        self.kitchen.changed(recipes=True)

    # Dinners

    @callback
    def place(self, meal_id: str | None, week: str, day: str, leftovers_of: str | None = None) -> Data:
        """Put a dinner on a day, or a leftovers night when there is no dinner. Hands out a ticket for undoing it."""
        meals = self.data["meals"]
        before = copy.deepcopy(meals)
        if meal_id is None:
            if any(meal["week"] == week and meal["day"] == day and meal["slot"] == rules.CONFIRMED and meal["type"] == rules.LEFTOVERS for meal in meals.values()):
                raise KitchenError(f"{rules.LONG_DAYS[day]} is a leftovers night already.")
            key = self.kitchen.add_meal(week, day, None, leftovers_of)
            title = meals[key]["title"]
            moved = [old for key, old in before.items() if key not in meals or meals[key]["slot"] != old["slot"]]
            said = [f"{old['title']} went back to the ideas." for old in moved if old["type"] != rules.LEFTOVERS]
        else:
            meal = self.kitchen._meal(meal_id)
            title, was, picked = meal["title"], meal["day"], meal["slot"] in (rules.CONFIRMED, rules.CARRY)
            moved = rules.place(self.data, meal_id, day)
            said = [
                f"{other['title']} moved to {rules.LONG_DAYS[was]}." if picked else f"{other['title']} went back to the ideas."
                for other in moved if picked or other["type"] != rules.LEFTOVERS
            ]  # fmt: skip
        changed = {
            key: {"before": copy.deepcopy(before.get(key)), "after": copy.deepcopy(meals.get(key))}
            for key in {**before, **meals} if before.get(key) != meals.get(key)
        }  # fmt: skip
        if not changed:
            return {"undo": None, "said": None}
        ticket = uuid.uuid4().hex
        self.kitchen.undo[ticket] = {"meals": changed}
        self._forget_old_tickets()
        self.kitchen.changed()
        if meal_id is not None and not picked:
            self.kitchen.tell("dinner_picked", {"dinner": title, "week": week, "day": day})
        return {"undo": ticket, "said": " ".join([f"{title} is on {rules.LONG_DAYS[day]}.", *said])}

    def _undo_place(self, ticket: str, changed: Data) -> None:
        """Put dinners back on the days they had."""
        meals = self.data["meals"]
        if any(meals.get(key) != what["after"] for key, what in changed.items()):
            raise KitchenError("Those dinners were changed again since. Nothing was undone.")
        for key, what in changed.items():
            if what["before"] is None:
                del meals[key]
            else:
                meals[key] = copy.deepcopy(what["before"])
        del self.kitchen.undo[ticket]
        self.kitchen.changed()

    # Recipe fields

    def _name(self, name: str, own: str | None = None) -> str:
        if (tidy := _tidy(name)) is None:
            raise KitchenError("A recipe needs a name.")
        for other in self.data["recipes"].values():
            if other["id"] != own and other["name"].lower() == tidy.lower():
                raise KitchenError(f"There already is a recipe called {other['name']}.")
        return tidy

    def _clean(self, recipe_id: str | None, changes: Data) -> Data:
        out = dict(changes)
        if "name" in out:
            out["name"] = self._name(out["name"], recipe_id)
        for key in ("protein", "total_time", "source", "source_link", "pairs_with"):
            if key in out:
                out[key] = _tidy(out[key])
        if "about" in out:
            out["about"] = (out["about"] or "").strip() or None
        if out.get("source_link") and not out["source_link"].lower().startswith(("https://", "http://")):
            raise KitchenError("The link has to start with https:// or http://.")
        if out.get("servings") is not None:
            out["servings"] = self._positive(out["servings"], "Servings")
        if "meal_types" in out:
            out["meal_types"] = list(dict.fromkeys(tidy for name in out["meal_types"] if (tidy := _tidy(name))))
        for key in TEXT_LISTS:
            if key in out:
                out[key] = [text.strip() for text in out[key] if text.strip()]
        if "nutrition" in out:
            out["nutrition"] = {key: self._positive(value, "Nutrition") for key in NUTRITION if (value := out["nutrition"].get(key))}
        return out

    @staticmethod
    def _positive(value: Any, what: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise KitchenError(f"{what} must be more than zero.")
        return value

    @callback
    def edit_recipe(self, recipe_id: str, changes: Data, was: Data | None = None) -> Data:
        """Change any of a recipe's fields. `was` is what the person saw, so two screens can't overwrite each other."""
        recipe = self.kitchen._recipe(recipe_id)
        for key, seen in (was or {}).items():
            if (recipe.get(key) or None) != (seen or None):
                raise KitchenError("Someone changed this on another screen first. Look at it again.")
        changes = self._clean(recipe_id, changes)
        with self._undoable([recipe_id]) as answer:
            recipe.update(changes)
        return answer

    @callback
    def edit_recipes(self, recipe_ids: list[str], changes: Data, meal: Data | None = None) -> Data:
        """Change the categories of several recipes together."""
        changes = self._clean(None, changes)
        with self._undoable(list(dict.fromkeys(recipe_ids))) as answer:
            for key in recipe_ids:
                recipe = self.data["recipes"][key]
                recipe.update(copy.deepcopy(changes))
                if meal and (name := _tidy(meal["name"])):
                    others = [had for had in recipe.get("meal_types") or [] if had != name]
                    recipe["meal_types"] = [*others, name] if meal["on"] else others
        return answer

    @callback
    def new_recipe(self, name: str) -> str:
        """Start an empty recipe."""
        key = uuid.uuid4().hex
        self.data["recipes"][key] = {
            "id": key, "name": self._name(name), "servings": None, "batch": None, "effort": None, "tier": "To try", "meal_types": ["Dinner"], "protein": None,
            "total_time": None, "source": None, "source_link": None, "pairs_with": None, "nutrition": {}, "notion_url": None, "about": None, "lines": [],
            "written": [], "steps": [], "notes": [], "photo": None,
        }  # fmt: skip
        self.kitchen.changed(recipes=True)
        return key

    # Deleting, with a way back

    @callback
    def delete_recipe(self, recipe_id: str, by: str) -> None:
        """Move a recipe to Recently deleted. Dinners being planned keep theirs."""
        recipe = self.kitchen._recipe(recipe_id)
        if any(entry["recipe"] == recipe_id for entry in self.data["extra"]["recipes"]):
            raise KitchenError("It's on the extra shopping list. Take it off there first.")
        meals = [meal for meal in self.data["meals"].values() if meal.get("recipe") == recipe_id]
        now = self.data["shopping_week"]
        for meal in meals:
            if meal["week"] >= now and meal["slot"] not in rules.EFFORTS:
                raise KitchenError(f"It's a picked dinner for {meal['day']} in the week of {meal['week']}. Take it off that day first.")
        ideas = [meal for meal in meals if meal["week"] >= now]
        for meal in ideas:
            del self.data["meals"][meal["id"]]
        eaten = [meal["id"] for meal in meals if meal["week"] < now]
        for key in eaten:
            self.data["meals"][key]["recipe"] = None
        del self.data["recipes"][recipe_id]
        trash = self.data.setdefault("trash", [])
        trash.insert(0, {"recipe": recipe, "ideas": ideas, "eaten": eaten, "at": dt_util.utcnow().isoformat(), "by": by})
        for gone in trash[TRASH_KEPT:]:
            self._drop_photo(gone["recipe"].get("photo"))
        del trash[TRASH_KEPT:]
        self.kitchen.changed(recipes=True)

    def _drop_photo(self, photo: str | None) -> None:
        kept = [*self.data["recipes"].values(), *(entry["recipe"] for entry in self.data.get("trash", [])[:TRASH_KEPT])]
        if photo and not any(recipe.get("photo") == photo for recipe in kept):
            photos.async_remove(self.kitchen.hass, photo)

    @callback
    def restore_recipe(self, recipe_id: str) -> None:
        """Bring a deleted recipe back, with the dinners it belonged to."""
        trash = self.data.get("trash", [])
        entry = next((entry for entry in trash if entry["recipe"]["id"] == recipe_id), None)
        if entry is None:
            raise KitchenError("That recipe is no longer in Recently deleted.")
        entry["recipe"]["name"] = self._name(entry["recipe"]["name"])
        self.data["recipes"][recipe_id] = entry["recipe"]
        for meal in entry["ideas"]:
            if meal["week"] >= self.data["shopping_week"]:
                self.data["meals"].setdefault(meal["id"], meal)
        for key in entry["eaten"]:
            if (meal := self.data["meals"].get(key)) and not meal.get("recipe"):
                meal["recipe"] = recipe_id
        trash.remove(entry)
        self.kitchen.changed(recipes=True)

    # The ingredient list as the recipe words it, and what is bought for it

    @callback
    def edit_written(self, recipe_id: str, index: int, was: str | None, text: str | None) -> Data:
        """Change (was and text), add (no was) or remove (no text) one line of the ingredient list."""
        recipe = self.kitchen._recipe(recipe_id)
        written = recipe.setdefault("written", [])
        text = _tidy(text)
        if was is not None and not (0 <= index < len(written) and written[index] == was):
            raise KitchenError("Someone changed this on another screen first. Look at it again.")
        if was is None and text is None:
            raise KitchenError("Type the ingredient first.")
        with self._undoable([recipe_id]) as answer:
            answer["said"] = None
            if was is None:
                written.insert(max(0, min(index, len(written))), text)
                answer["said"] = self._buy_for(recipe, text)
            else:
                linked = next(row["lines"] for at, row in enumerate(rules.rows(self.data, recipe)["rows"]) if at == index)
                shared = self._shared(recipe, index)
                if text is None:
                    del written[index]
                    answer["said"] = self._stop_buying(recipe, was, linked, shared)
                elif text != was:
                    written[index] = text
                    answer["said"] = self._follow(recipe, was, text, linked, shared) if linked else self._buy_for(recipe, text)
            if recipe.get("ignored"):
                recipe["ignored"] = [line for line in recipe["ignored"] if line in written]
        return answer

    @callback
    def move_written(self, recipe_id: str, field: str, index: int, was: str, to: int) -> Data:
        """Put a line of the ingredients, steps or notes somewhere else."""
        recipe = self.kitchen._recipe(recipe_id)
        lines = recipe.get(field) or []
        if not (0 <= index < len(lines) and lines[index] == was):
            raise KitchenError("Someone changed this on another screen first. Look at it again.")
        with self._undoable([recipe_id]) as answer:
            lines.insert(max(0, min(to, len(lines) - 1)), lines.pop(index))
        return answer

    def _shared(self, recipe: Data, index: int) -> set[int]:
        """Shopping lines that also cover another line of the recipe, such as butter used twice."""
        rows = rules.rows(self.data, recipe)["rows"]
        return {line for at, row in enumerate(rows) if at != index for line in row["lines"]}

    def _buy_for(self, recipe: Data, text: str) -> str | None:
        """Put a new ingredient on the shopping side when there's only one way to read it."""
        if text.startswith("# ") or not quantity.to_buy(text):
            return None
        guess = quantity.suggest(text, list(self.data["ingredients"].values()))
        if not guess["ingredient"] or not guess["qty"]:
            return None
        recipe["lines"].append({"ingredient": guess["ingredient"], "qty": guess["qty"], "as_written": text, "checked": False})
        return f"Shopping for {self._show(recipe['lines'][-1])}."

    def _show(self, line: Data) -> str:
        item = self.data["ingredients"][line["ingredient"]]
        unit = "" if item["unit"] == "count" else f"{item['unit']} "
        return f"{quantity.plain(line['qty'] or 0)} {unit}{item['name']}"

    def _follow(self, recipe: Data, was: str, text: str, linked: list[int], shared: set[int]) -> str:
        """Bring what is bought along with a change of wording, or ask about it."""
        scale = quantity.scale(was, text)
        said = []
        for at in linked:
            line = recipe["lines"][at]
            item = self.data["ingredients"].get(line.get("ingredient") or "")
            if item is None:
                continue
            same = quantity.names(item["name"], text) or not quantity.names(item["name"], was)
            if same and scale == 1:
                if at not in shared:
                    line["as_written"] = text
                continue
            if same and scale and at not in shared and line.get("qty") is not None:
                line.update(qty=round(line["qty"] * scale, 3), as_written=text)
                line.pop("ask", None)
                said.append(f"Now shopping for {self._show(line)}.")
                continue
            line.update(checked=False, ask=f"The recipe now says “{text}”. The list still buys {self._show(line)}.")
            if at not in shared:
                line["as_written"] = text
            said.append(f"Check the shopping amount: the list still buys {self._show(line)}.")
        return " ".join(dict.fromkeys(said)) or None  # type: ignore[return-value]

    def _stop_buying(self, recipe: Data, was: str, linked: list[int], shared: set[int]) -> str | None:
        own = [at for at in linked if at not in shared]
        gone = [self._show(recipe["lines"][at]) for at in own if recipe["lines"][at].get("ingredient") in self.data["ingredients"]]
        for at in linked:
            if at in shared:
                recipe["lines"][at].update(checked=False, ask=f"“{was}” was taken out. The list still buys {self._show(recipe['lines'][at])}.")
        for at in sorted(own, reverse=True):
            del recipe["lines"][at]
        rules.tidy_choices(recipe)
        return f"Also off the shopping list: {', '.join(gone)}." if gone else None

    @callback
    def swap_line(self, recipe_id: str, index: int, ingredient: str | None, new: str, qty: float) -> Data:
        """Buy a different ingredient on this line."""
        lines, index = self.kitchen._line(recipe_id, index, ingredient)
        if new not in self.data["ingredients"]:
            raise KitchenError("Choose an ingredient from the list.")
        if lines[index].get("choice"):
            raise KitchenError("This is one of a choice. Take it off, then add the other ingredient.")
        with self._undoable([recipe_id]) as answer:
            lines[index].update(ingredient=new, qty=self._positive(qty, "The amount"), checked=True)
            lines[index].pop("ask", None)
        return answer

    # Ingredients

    def _users(self, ingredient_id: str) -> list[Data]:
        return [recipe for recipe in self.data["recipes"].values() if any(line.get("ingredient") == ingredient_id for line in recipe["lines"])]

    def pantry(self) -> list[Data]:
        """Every ingredient in full, with the recipes that use it."""
        used: dict[str, list[Data]] = {}
        today = self.kitchen.today()
        for recipe in self.data["recipes"].values():
            for key in {line.get("ingredient") for line in recipe["lines"]}:
                used.setdefault(key or "", []).append({"id": recipe["id"], "name": recipe["name"]})
        return [
            {
                **item, "used": sorted(used.get(item["id"], []), key=lambda row: row["name"].lower()), "buys": products.brand_of(self.data, item),
                "brands": products.brands(item), "why": products.why_research(self.data, item, today), **self._priced(item, today),
            }
            for item in sorted(self.data["ingredients"].values(), key=lambda item: item["name"].lower())
        ]

    def _priced(self, item: Data, today: str) -> Data:
        """The price of the package that's bought for a small need, and how old it is."""
        options = [size for size in products.on_sale_here(self.data, item) if size.get("each") is not None]
        if options:
            size = min(options, key=lambda size: size["each"])
            return {"costs": size["each"], "costs_for": size["size"], "costs_at": size["at"], "costs_old": products.is_stale(self.data, size["at"], today)}
        if item.get("price") is not None:
            return {"costs": item["price"], "costs_for": item.get("package"), "costs_at": item.get("price_at"), "costs_old": products.is_stale(self.data, item.get("price_at"), today)}
        return {"costs": None, "costs_for": None, "costs_at": None, "costs_old": False}

    @callback
    def edit_ingredient(self, ingredient_id: str, changes: Data) -> None:
        """Change what an ingredient is called, where it's found or how it's measured."""
        if (item := self.data["ingredients"].get(ingredient_id)) is None:
            raise KitchenError("That ingredient is no longer here.")
        changes = dict(changes)
        if "name" in changes:
            name = _tidy(changes["name"])
            if name is None:
                raise KitchenError("An ingredient needs a name.")
            for other in self.data["ingredients"].values():
                if other["id"] != ingredient_id and other["name"].lower() == name.lower():
                    raise KitchenError(f"{other['name']} is already there.")
            changes["name"] = name
        if changes.get("price") is not None:
            self._positive(changes["price"], "The price")
        for key in ("keeps", "notes"):
            if isinstance(changes.get(key), str):
                changes[key] = _tidy(changes[key])
        unit = changes.pop("unit", None)
        if unit and unit != item["unit"]:
            self._remeasure(item, unit)
        if changes:
            self.kitchen.ingredient(ingredient_id, changes)
        # Undoing an older recipe change could bring back amounts in the old unit.
        self.kitchen.undo.clear()
        self.kitchen.changed(recipes=True)

    def _remeasure(self, item: Data, unit: str) -> None:
        """Measure an ingredient in another unit, turning every amount that uses it along with it."""
        trash = [entry["recipe"] for entry in self.data.get("trash", [])]
        lines = [line for recipe in (*self.data["recipes"].values(), *trash) for line in recipe["lines"] if line.get("ingredient") == item["id"]]
        by = quantity.convert(1.0, item["unit"], unit)
        if by is None:
            if lines:
                raise KitchenError(f"{item['name']} is used in recipes in {item['unit']}, and that can't be turned into {unit}. Add a new ingredient instead.")
            item.update(unit=unit, on_hand=None, size_checked=False)
            self.data["sizes"].pop(item["id"], None)
            return
        for line in lines:
            if line.get("qty") is not None:
                line["qty"] = round(line["qty"] * by, 4)
        for key in ("package_size", "on_hand"):
            if item.get(key) is not None:
                item[key] = round(item[key] * by, 4)
        for size in item.get("sizes") or []:
            if size.get("holds"):
                size["holds"] = round(size["holds"] * by, 4)
        item["edited_at"] = dt_util.utcnow().isoformat()
        # These hold amounts in the old unit. The size on the ingredient itself has been turned.
        self.data["sizes"].pop(item["id"], None)
        if said := self.data["extra"]["house"].get(item["id"]):
            said.pop("on_hand", None)
        item["unit"] = unit

    @callback
    def new_ingredient(self, new: Data) -> str:
        """Add an ingredient without a recipe."""
        item = self.kitchen.new_ingredient(new)
        self.data["ingredients"][item["id"]] = item
        self.kitchen.changed(recipes=True)
        return item["id"]

    @callback
    def delete_ingredient(self, ingredient_id: str) -> None:
        """Remove an ingredient nothing uses."""
        if (item := self.data["ingredients"].get(ingredient_id)) is None:
            raise KitchenError("That ingredient is no longer here.")
        if users := self._users(ingredient_id):
            raise KitchenError(f"{item['name']} is used in {users[0]['name']}{f' and {len(users) - 1} more' if len(users) > 1 else ''}.")
        if any(line.get("ingredient") == ingredient_id for entry in self.data.get("trash", []) for line in entry["recipe"]["lines"]):
            raise KitchenError(f"A recipe in Recently deleted uses {item['name']}, so it stays in case you bring that back.")
        del self.data["ingredients"][ingredient_id]
        self.data["sizes"].pop(ingredient_id, None)
        self.data["extra"]["house"].pop(ingredient_id, None)
        self.kitchen.undo.clear()
        self.kitchen.changed(recipes=True)
