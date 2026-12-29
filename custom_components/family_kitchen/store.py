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

from . import photos, products, quantity, rules
from .const import DOMAIN
from .rules import Data

STORAGE_VERSION = 1
SAVE_DELAY = 1
PAST_RUNS = 20
IMPORT_FORMAT = "family_kitchen"
TEXT_FORMAT = "family_kitchen_text"
TEXT_FIELDS = ("written", "steps", "notes")

RECIPE_FIELDS = {
    "id", "name", "servings", "batch", "effort", "tier", "meal_types", "protein", "total_time", "source",
    "source_link", "pairs_with", "nutrition", "notion_url", "lines", "about", "written", "steps", "notes", "ignored",
    "photo", "review",
}  # fmt: skip
INGREDIENT_FIELDS = {
    "id", "name", "category", "unit", "package", "package_size", "on_hand", "had", "have_it", "staple",
    "size_checked", "keeps", "price", "price_at", "notes", "first_time", "brand", "brand_to_choose", "sizes", "research", "pinned", "edited_at", "added",
}  # fmt: skip
MEAL_FIELDS = {
    "id", "week", "day", "slot", "type", "title", "recipe", "servings", "already_bought", "carried", "cooked",
    "rating", "why", "added", "option", "moved_to", "by", "picks", "leftovers_of",
}  # fmt: skip


class KitchenError(HomeAssistantError):
    """Something the person can fix. The text is shown to them."""


def _empty(week: str) -> Data:
    return {"recipes": {}, "ingredients": {}, "meals": {}, "approvals": {}, "shopping_week": week, "calendar": {}, "carts": {}, "sizes": {}, "extra": _no_extra(), "trash": [], "orders": [], "settings": {}}


def _no_extra(past: list[Data] | None = None) -> Data:
    """The extra list with nothing on it."""
    return {"recipes": [], "house": {}, "past": past or []}


def _new_id() -> str:
    return uuid.uuid4().hex


class Kitchen:
    """Holds the data, applies changes, saves them and tells open pages."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the kitchen."""
        self.hass = hass
        self._store: Store[Data] = Store(hass, STORAGE_VERSION, DOMAIN, private=True)
        self.data: Data = _empty(self.this_week())
        self._listeners: list[Callable[[], None]] = []
        self._warnings: dict[str, list[Data]] | None = None
        self.closed = False
        # The latest changes people made, for taking one back. Not saved: a restart settles them.
        self.undo: dict[str, Data] = {}
        self._costs: dict[str, Data] | None = None
        self._watchers: list[Callable[[str, Data], None]] = []
        self._news: list[tuple[str, Data]] = []
        # Set by the calendar bridge, shown on the Dinners page.
        self.calendar_status: Data = {"on": False, "taken": [], "error": None}

    @staticmethod
    def this_week() -> str:
        """The Monday of the current week, in the house's time zone."""
        return rules.monday(dt_util.now().date())

    async def async_load(self) -> None:
        """Read the saved data."""
        if saved := await self._store.async_load():
            self.data = {**_empty(self.this_week()), **saved}
            caught_up = products.catch_up(self.data)
            if self._add_blocks() or caught_up:
                self._store.async_delay_save(lambda: self.data, SAVE_DELAY)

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
    def async_watch(self, watcher: Callable[[str, Data], None]) -> Callable[[], None]:
        """Call the watcher when something happens worth an automation, such as a list being approved."""
        self._watchers.append(watcher)
        return lambda: self._watchers.remove(watcher)

    @callback
    def tell(self, what: str, about: Data) -> None:
        """Say that something happened, once everything that goes with it is done."""
        if not self._news:
            self.hass.loop.call_soon(self._spread)
        self._news.append((what, about))

    @callback
    def take_back(self) -> None:
        """Forget what was about to be said, because it was undone."""
        self._news.clear()

    @callback
    def _spread(self) -> None:
        news, self._news = self._news, []
        for what, about in news:
            for watcher in list(self._watchers):
                watcher(what, about)

    @callback
    def changed(self, recipes: bool = False) -> None:
        self._add_blocks()
        self._name_leftovers()
        self._costs = None
        if recipes:
            self._warnings = None
        self._store.async_delay_save(lambda: self.data, SAVE_DELAY)
        for listener in list(self._listeners):
            listener()

    def _add_blocks(self) -> bool:
        """A cheese that comes in several forms gets a block to buy in their place."""
        names = rules.missing_blocks(self.data)
        for name in names:
            key = _new_id()
            self.data["ingredients"][key] = {
                "id": key, "name": f"{name}, block", "category": "Dairy & eggs", "unit": "oz", "package": "8 oz block", "package_size": 8, "on_hand": None, "had": None,
                "have_it": False, "staple": False, "size_checked": False, "keeps": "A few weeks", "price": None, "notes": "Bought when dinners need this cheese in more than one form.",
            }  # fmt: skip
        return bool(names)

    def _name_leftovers(self) -> None:
        """A leftovers night says whose leftovers, for as long as that dinner is on the plan."""
        meals = self.data["meals"]
        for meal in meals.values():
            if key := meal.get("leftovers_of"):
                of = meals.get(key)
                if of and of["slot"] == rules.CONFIRMED and of["week"] == meal["week"]:
                    recipe = self.data["recipes"].get(of.get("recipe") or "")
                    meal["title"] = f"Leftovers: {recipe['name'] if recipe else of['title']}"
                else:
                    meal.update(leftovers_of=None, title="Leftovers")

    @staticmethod
    def today() -> str:
        """The date in the house's time zone."""
        return dt_util.now().date().isoformat()

    @property
    def costs(self) -> dict[str, Data]:
        """What each recipe's food costs, for the recipes with any price (kept until something changes)."""
        if self._costs is None:
            found = {key: rules.recipe_cost(self.data, recipe) for key, recipe in self.data["recipes"].items()}
            self._costs = {key: cost for key, cost in found.items() if cost}
        return self._costs

    @callback
    def async_set_calendar(self, sent: Data, status: Data) -> None:
        """Keep what the calendar bridge has sent, and show how it went."""
        if sent != self.data["calendar"]:
            self.data["calendar"] = sent
            self._store.async_delay_save(lambda: self.data, SAVE_DELAY)
        if status != self.calendar_status:
            self.calendar_status = status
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
        past = rules.history(self.data)
        warnings = self.warnings
        missing = {key: found for key, recipe in self.data["recipes"].items() if (found := rules.missing_lines(self.data, recipe))}
        extra = self.data["extra"]
        ours = products.setting(self.data, "servings")
        view = self.list_view(week, missing)
        return {
            **view,
            "settings": {key: products.setting(self.data, key) for key in products.SETTINGS},
            "week": week,
            "extra": {
                **self.list_view(rules.EXTRA, missing),
                "recipes": [
                    {**meal, "makes": rules.servings_to_make(meal, recipe, ours), "choices": rules.choices(recipe, meal["picks"])}
                    for meal in rules.extra_meals(self.data)
                    for recipe in [self.data["recipes"].get(meal["recipe"])]
                ],
                "past": extra["past"],
            },
            "shopping_week": self.data["shopping_week"],
            "calendar_week": self.this_week(),
            "today": dt_util.now().date().isoformat(),
            "meals": [
                self._meal_view(meal, view["list"]["money"]["total"], ours)
                for meal in sorted(self.data["meals"].values(), key=rules.meal_order)
                if meal["week"] == week
            ],
            "next_week_ideas": sum(meal["week"] == rules.next_week(self.data["shopping_week"]) and meal["slot"] in rules.EFFORTS for meal in self.data["meals"].values()),
            "calendar": self.calendar_status,
            "orders": self.data["orders"][:20],
            "trash": [{"id": entry["recipe"]["id"], "name": entry["recipe"]["name"], "at": entry["at"], "by": entry["by"]} for entry in self.data["trash"]],
            "recipes": [
                {
                    **{key: recipe.get(key) for key in ("id", "name", "servings", "effort", "tier", "meal_types", "protein", "total_time", "photo", "source", "batch")},
                    "items": sorted({self.data["ingredients"][line["ingredient"]]["name"] for line in recipe["lines"] if line.get("ingredient") in self.data["ingredients"]}),
                    "warnings": len(warnings.get(recipe["id"], [])),
                    "missing": len(missing.get(recipe["id"], [])),
                    "history": past.get(recipe["id"]),
                    "cost": self.costs.get(recipe["id"]),
                    "review": {key: recipe["review"][key] for key in ("by", "new")} if recipe.get("review") else None,
                }
                for recipe in sorted(self.data["recipes"].values(), key=lambda recipe: recipe["name"].lower())
            ],
        }  # fmt: skip

    def _meal_view(self, meal: Data, total: float, ours: float) -> Data:
        """A dinner with everything its card shows."""
        recipe = self.data["recipes"].get(meal.get("recipe") or "")
        out = {
            **meal, "effort": (recipe or {}).get("effort"), "photo": (recipe or {}).get("photo"), "makes": rules.servings_to_make(meal, recipe, ours),
            "serves": (recipe or {}).get("servings"), "usual": rules.servings_to_make({**meal, "servings": None}, recipe, ours), "choices": rules.choices(recipe, meal.get("picks")), "cost": None, "adds": None,
        }  # fmt: skip
        if recipe and self.costs.get(recipe["id"]):
            out["cost"] = rules.recipe_cost(self.data, recipe, rules.batches_of(self.data, meal) or 1, meal.get("picks"))
            if meal["slot"] in rules.EFFORTS:
                # What the week's list would come to with this one on it as well. Packages are shared, so this isn't its own cost.
                trial = rules.with_changes(self.data, lambda copy: copy["meals"][meal["id"]].update(slot=rules.CONFIRMED))
                out["adds"] = round(rules.list_total(trial, meal["week"]) - total, 2)
        return out

    def try_out(self, meal_id: str | None, week: str) -> Data:
        """What the week would come to with a dinner on each day, and with half or double of it."""
        now = rules.shopping_list(self.data, week)
        total = round(sum(line["cost"] or 0 for line in now["buy"]), 2)
        days: Data = {}
        for day in rules.DAYS:

            def put(copy: Data, day: str = day) -> None:
                if meal_id is None:
                    copy["meals"]["leftovers"] = {"id": "leftovers", "week": week, "day": day, "slot": rules.CONFIRMED, "type": rules.LEFTOVERS, "title": "Leftovers", "recipe": None}
                    rules.confirm(copy, "leftovers")
                else:
                    rules.place(copy, meal_id, day)

            days[day] = round(rules.list_total(rules.with_changes(self.data, put), week) - total, 2)
        out: Data = {"total": total, "known": any(line["cost"] for line in now["buy"]) or any(days.values()), "days": days, "batches": []}
        meal = self._meal(meal_id) if meal_id else None
        recipe = self.data["recipes"].get(meal.get("recipe") or "") if meal else None
        if meal and recipe and recipe.get("servings") and not meal.get("already_bought"):

            def result(servings: float | None) -> tuple[int, float]:
                trial = rules.with_changes(self.data, lambda copy: copy["meals"][meal["id"]].update(slot=rules.CONFIRMED, servings=servings))
                buy = rules.shopping_list(trial, week)["buy"]
                return sum(line["packages"] for line in buy), round(sum(line["cost"] or 0 for line in buy), 2)

            packages, cost = result(meal.get("servings"))
            for choice in rules.batch_choices(recipe, products.setting(self.data, "servings")):
                more, dearer = result(choice["servings"])
                out["batches"].append({**choice, "packages": more - packages, "cost": round(dearer - cost, 2)})
        return out

    def list_view(self, week: str, missing: dict[str, list[str]] | None = None) -> Data:
        """One shopping list, with what to check, its approval and its cart."""
        if missing is None:
            missing = {key: found for key, recipe in self.data["recipes"].items() if (found := rules.missing_lines(self.data, recipe))}
        current = rules.shopping_list(self.data, week)
        current["money"] = products.money(self.data, current["buy"], self.today())
        approval = self.data["approvals"].get(week)
        warnings = self.warnings
        current["notices"] = [
            {"title": meal["title"], "day": meal["day"], "recipe": meal["recipe"], "missing": missing.get(meal["recipe"], []), "amounts": [warning["text"] for warning in warnings.get(meal["recipe"], [])], "review": self.data["recipes"][meal["recipe"]].get("review")}
            for meal in [*current["meals"], *(problem for problem in current["problems"] if problem.get("recipe"))]
            if meal["recipe"] in missing or meal["recipe"] in warnings or self.data["recipes"][meal["recipe"]].get("review")
        ]
        return {
            "list": current,
            "cart": self._cart(week, current),
            "approval": approval and {"by": approval["by"], "at": approval["at"], "words": approval.get("words"), "changes": rules.changes(approval["list"], current)},
        }

    def _cart(self, week: str, current: Data) -> Data | None:
        """The last cart report, and whether it still belongs to the list."""
        if (report := self.data["carts"].get(week)) is None:
            return None
        lines = [{**line, "learned": line["ingredient"] in self.data["sizes"]} for line in report["lines"]]
        return {**report, "lines": lines, "old": week not in self.data["approvals"] or current["fingerprint"] != report["fingerprint"]}

    def recipe(self, recipe_id: str, batches: float = 1) -> Data:
        """One recipe in full. For more or less of it, the ingredient list is also given in those amounts."""
        recipe = self._recipe(recipe_id)
        lines = []
        for line in recipe["lines"]:
            item = self.data["ingredients"].get(line.get("ingredient") or "", {})
            lines.append({**line, "name": item.get("name"), "unit": item.get("unit"), "staple": item.get("staple")})
        everything = list(self.data["ingredients"].values())
        missing = [{"text": text, **quantity.suggest(text, everything)} for text in rules.missing_lines(self.data, recipe)]
        return {**recipe, "lines": lines, "choices": rules.choices(recipe), "missing": missing, "warnings": self.warnings.get(recipe_id, []), "history": rules.history(self.data).get(recipe_id), **rules.rows(self.data, recipe),
            "minutes": quantity.minutes(recipe.get("total_time")), "cost": rules.recipe_cost(self.data, recipe, batches), "batches": batches,
            "scaled": [quantity.rescale(text, batches) for text in recipe.get("written") or []] if batches != 1 else None}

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
            self.tell("dinner_picked", {"dinner": meal["title"], "week": meal["week"], "day": meal["day"]})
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
            if value:
                self.tell("dinner_cooked", {"dinner": meal["title"], "week": meal["week"], "day": meal["day"]})
        elif action == "rate":
            if value is not None and value not in rules.RATINGS:
                raise KitchenError("That isn't one of the ratings.")
            meal["rating"] = value
        elif action == "move":
            if value not in rules.DAYS:
                raise KitchenError("That isn't a day of the week.")
            meal["day"] = value
        elif action == "pick":
            self._pick(meal, value)
        self.changed()

    def _pick(self, meal: Data, value: Any) -> None:
        """Choose between a recipe's either/or ingredients for one dinner. No options means the usual one."""
        if not isinstance(value, dict):
            raise KitchenError("Say what to choose between.")
        if meal.get("already_bought"):
            raise KitchenError("That dinner is already bought.")
        found = next((group for group in rules.choices(self.data["recipes"].get(meal.get("recipe") or "")) if group["group"] == value["group"]), None)
        if found is None or not {*value["options"]} <= {option["name"] for option in found["options"]}:
            raise KitchenError("The recipe no longer has that choice. Try again.")
        others = [pick for pick in meal.get("picks") or [] if (rules.split_choice(pick) or ("",))[0] != found["group"]]
        meal["picks"] = [*others, *(f"{found['group']}: {option}" for option in dict.fromkeys(value["options"]))]

    @callback
    def add_meal(self, week: str, day: str, recipe_id: str | None, leftovers_of: str | None = None) -> str:
        """Put a recipe on a day as a picked dinner, or a leftovers night when there is no recipe."""
        if leftovers_of is not None and (recipe_id or self._meal(leftovers_of)["week"] != week):
            raise KitchenError("Leftovers have to be from a dinner in the same week.")
        recipe = self._recipe(recipe_id) if recipe_id else None
        key = _new_id()
        self.data["meals"][key] = {
            "id": key, "week": week, "day": day, "slot": rules.CONFIRMED, "added": bool(recipe),
            "type": "Cook" if recipe else rules.LEFTOVERS, "title": recipe["name"] if recipe else "Leftovers",
            "recipe": recipe_id, "servings": None, "already_bought": False, "cooked": False, "rating": None, "why": None,
            **({"leftovers_of": leftovers_of} if leftovers_of else {}),
        }  # fmt: skip
        if recipe:
            self.tell("dinner_picked", {"dinner": recipe["name"], "week": week, "day": day})
        if recipe is None:
            # Leftovers replace the picked dinner. A recipe is added beside it.
            rules.confirm(self.data, key)
        self.changed()
        return key

    @callback
    def start_week(self, week: str) -> list[str]:
        """Move on to a week."""
        try:
            moved = rules.start_week(self.data, week, _new_id)
        except ValueError as err:
            raise KitchenError(str(err)) from err
        # Package sizes learned from the last cart. Changing them mid-week would undo the approval.
        for key, size in self.data["sizes"].items():
            if key in self.data["ingredients"]:
                # Someone chose this package, so it goes before the sizes on file.
                self.data["ingredients"][key].update(size, size_checked=True, pinned=bool(self.data["ingredients"][key].get("sizes")))
        self.data["sizes"] = {}
        self.changed()
        self.tell("week_started", {"week": week, "carried_over": moved})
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
        if changes.keys() & {"package", "package_size", "pinned"}:
            # A person's own size goes before what the store page said, and has to be approved again.
            item["edited_at"] = dt_util.utcnow().isoformat()
            if "package_size" in changes and products.on_sale_here(self.data, item):
                changes.setdefault("pinned", True)
        if "price" in changes:
            changes["price_at"] = self.today() if changes["price"] is not None else None
        item.update(changes)
        if changes.get("have_it"):
            item.pop("first_time", None)
        self.changed()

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
        self.changed()
        self.tell("list_approved", {"week": week, "by": by, "things": len(current["buy"]), "total": round(sum(line["cost"] or 0 for line in current["buy"]), 2)})

    @callback
    def withdraw(self, week: str) -> None:
        """Take an approval back."""
        self.data["approvals"].pop(week, None)
        self.changed()

    # What the store sells

    def _item(self, ingredient_id: str) -> Data:
        if (item := self.data["ingredients"].get(ingredient_id)) is None:
            raise KitchenError("That ingredient is no longer here.")
        return item

    @callback
    def set_brand(self, ingredient_id: str, brand: str | None, choose: bool = False) -> None:
        """Buy an ingredient in this brand from now on, or ask for the brands there are. No brand goes back to the usual one."""
        item = self._item(ingredient_id)
        if choose:
            item["brand_to_choose"] = True
        else:
            brand = products.brand_name(brand) if products.tidy(brand) else None
            known = next((size["brand"] for size in item.get("sizes") or [] if products.same(size["brand"], brand)), brand)
            item["brand"] = None if products.same(known, products.setting(self.data, "brand")) else known
            item.pop("brand_to_choose", None)
            item.pop("pinned", None)
            item["edited_at"] = dt_util.utcnow().isoformat()
        self.changed()

    @callback
    def edit_size(self, ingredient_id: str, size_id: str, changes: Data) -> None:
        """Correct one size on file: how much it holds, its price, or that it's gone."""
        item = self._item(ingredient_id)
        size = next((size for size in item.get("sizes") or [] if size["id"] == size_id), None)
        if size is None:
            raise KitchenError("That size is no longer on file.")
        if changes.get("remove"):
            item["sizes"].remove(size)
        if changes.get("holds") is not None:
            size.update(holds=_positive(changes["holds"], "What it holds"), by_hand=True)
        if changes.get("price") is not None:
            size.update(price=_positive(changes["price"], "The price"), by_weight=False, at=self.today(), source="person")
            size.setdefault("history", []).append({"at": self.today(), "price": size["price"]})
        products.read_size(item, size)
        item["edited_at"] = dt_util.utcnow().isoformat()
        self.changed()

    @callback
    def set_settings(self, changes: Data) -> None:
        """Change what the whole kitchen goes by."""
        for key in ("servings", "stale_days"):
            if key in changes:
                _positive(changes[key], {"servings": "Servings", "stale_days": "The number of days"}[key])
        if "brand" in changes:
            changes["brand"] = products.tidy(changes["brand"]) or products.STORE_BRAND
        # Only what changes the list has to be approved again.
        if any(changes.get(key, products.setting(self.data, key)) != products.setting(self.data, key) for key in ("brand",)):
            changes["edited_at"] = dt_util.utcnow().isoformat()
        self.data["settings"] = {**self.data["settings"], **changes}
        self.changed()

    @callback
    def load_research(self, text: str) -> Data:
        """Load a price or brand file an AI app kept while there were no tools for it."""
        kind, rows, bad = products.read_files(text)
        if not rows:
            raise KitchenError("There is nothing in that file that can be read. It has to be meijer-research.csv or brand-choices.csv.")
        names = {products.tidy(item["name"]).lower(): item for item in self.data["ingredients"].values()}
        done = 0
        unread: list[str] = []
        for row in rows:
            if (item := names.get(row["ingredient"].lower())) is None:
                bad.append(f"No ingredient is called “{row['ingredient']}”")
                continue
            done += 1
            if kind == "brands":
                self.set_brand(item["id"], row["brand"])
            elif not products.researched(item) or products.researched(item) <= row["at"]:
                unread += products.record(self.data, item, [row], row["at"], row["store"], "research")["unread"]
        self.changed()
        return {"kind": kind, "rows": done, "skipped": list(dict.fromkeys(bad))[:20], "unread": unread[:20]}

    # Shopping outside the plan

    def _extra(self, entry_id: str) -> Data:
        if (entry := next((entry for entry in self.data["extra"]["recipes"] if entry["id"] == entry_id), None)) is None:
            raise KitchenError("That recipe is no longer on the extra list.")
        return entry

    @callback
    def extra_add(self, recipe_id: str) -> None:
        """Shop for a recipe on its own."""
        recipe = self._recipe(recipe_id)
        entries = self.data["extra"]["recipes"]
        if any(entry["recipe"] == recipe_id for entry in entries):
            raise KitchenError(f"{recipe['name']} is already on the extra list. Change its servings there.")
        entries.append({"id": _new_id(), "recipe": recipe_id, "servings": None, "picks": []})
        self.changed()

    @callback
    def extra_change(self, entry_id: str, action: str, value: Any = None) -> None:
        """Change how much to make, choose between ingredients, or take a recipe off."""
        entry = self._extra(entry_id)
        if action == "servings":
            entry["servings"] = _positive(value, "Servings") if value is not None else None
        elif action == "pick":
            self._pick(entry, value)
        elif action == "remove":
            self.data["extra"]["recipes"].remove(entry)
        self.changed()

    @callback
    def extra_house(self, ingredient_id: str, changes: Data) -> None:
        """Say what is in the house for the extra list. The weekly ticks are separate."""
        if ingredient_id not in self.data["ingredients"]:
            raise KitchenError("That ingredient is no longer here.")
        if changes.get("on_hand") is not None and not (math.isfinite(changes["on_hand"]) and changes["on_hand"] >= 0):
            raise KitchenError("The amount on hand can't be less than nothing.")
        self.data["extra"]["house"].setdefault(ingredient_id, {}).update(changes)
        self.changed()

    @callback
    def extra_clear(self) -> None:
        """Finish the extra list. What was on it is kept to look back at, or to use again."""
        extra = self.data["extra"]
        if not extra["recipes"]:
            raise KitchenError("The extra list is already empty.")
        approval = self.data["approvals"].pop(rules.EXTRA, None)
        self.data["carts"].pop(rules.EXTRA, None)
        bought = approval["list"]["buy"] if approval else []
        for line in bought:
            if item := self.data["ingredients"].get(line["ingredient"]):
                item.pop("first_time", None)
        run = {
            "id": _new_id(), "at": dt_util.utcnow().isoformat(), "bought": [f"{line['name']}: {line['packages']} × {line['package']}" for line in bought],
            "recipes": [
                {"recipe": meal["recipe"], "title": meal["title"], "servings": rules.servings_to_make(meal, self.data["recipes"].get(meal["recipe"]), products.setting(self.data, "servings")), "picks": meal["picks"] or []}
                for meal in rules.extra_meals(self.data)
            ],
        }  # fmt: skip
        self.data["extra"] = _no_extra([run, *extra["past"]][:PAST_RUNS])
        self.changed()

    @callback
    def extra_again(self, run_id: str) -> None:
        """Put an earlier extra list's recipes back on."""
        extra = self.data["extra"]
        run = next((run for run in extra["past"] if run["id"] == run_id), None)
        if run is None:
            raise KitchenError("That list is no longer kept.")
        here = {entry["recipe"] for entry in extra["recipes"]}
        added = [entry for entry in run["recipes"] if entry["recipe"] in self.data["recipes"] and entry["recipe"] not in here]
        if not added:
            raise KitchenError("Those recipes are already on the list, or no longer in the book.")
        extra["recipes"] += [{"id": _new_id(), "recipe": entry["recipe"], "servings": entry["servings"], "picks": list(entry["picks"])} for entry in added]
        self.changed()

    # Recipes

    @callback
    def set_photo(self, recipe_id: str, photo: str | None) -> None:
        """Show a picture on a recipe, and throw away the one it replaces."""
        recipe = self._recipe(recipe_id)
        if photo is not None and not photos.is_ours(self.hass, photo):
            raise KitchenError("That photo didn't arrive. Try adding it again.")
        old, recipe["photo"] = recipe.get("photo"), photo
        if old and not any(other.get("photo") == old for other in self.data["recipes"].values()):
            photos.async_remove(self.hass, old)
        self.changed()

    def _line(self, recipe_id: str, index: int, ingredient: str | None) -> tuple[list[Data], int]:
        """A recipe's lines, once it's sure the line is still the one on the person's screen."""
        lines = self._recipe(recipe_id)["lines"]
        if not 0 <= index < len(lines) or lines[index].get("ingredient") != ingredient:
            raise KitchenError("That recipe was changed on another screen. Try again.")
        return lines, index

    def ingredients(self) -> list[Data]:
        """Everything the store side knows, for choosing from."""
        return sorted(
            ({key: item.get(key) for key in ("id", "name", "category", "unit", "package")} for item in self.data["ingredients"].values()),
            key=lambda item: item["name"].lower(),
        )

    def new_ingredient(self, new: Data) -> Data:
        """An ingredient for the store side, checked but not saved."""
        name = " ".join(new["name"].split())
        if not name:
            raise KitchenError("Give the ingredient a name.")
        for item in self.data["ingredients"].values():
            if item["name"].lower() == name.lower():
                raise KitchenError(f"{item['name']} is already there. Choose it from the list.")
        size = _positive(new["package_size"], "What one package holds")
        return {
            "id": _new_id(), "name": name, "category": new["category"], "unit": new["unit"],
            "package": " ".join(new["package"].split()) or f"package of {size:g}", "package_size": size, "on_hand": None,
            "have_it": new["staple"], "staple": new["staple"], "size_checked": False, "keeps": None, "price": None, "notes": None, "added": self.today(),
        }  # fmt: skip

    @callback
    def add_line(self, recipe_id: str, wording: str, qty: float, ingredient: str | None, new: Data | None, instead_of: Data | None = None) -> None:
        """Put an ingredient on a recipe's shopping side, adding it to the store side first if it's new.

        With instead_of it becomes another version of that line, to choose between when planning.
        """
        recipe = self._recipe(recipe_id)
        qty = _positive(qty, "The amount")
        other = None
        if instead_of is not None:
            lines, index = self._line(recipe_id, instead_of["line"], instead_of["ingredient"])
            other = lines[index]
            if other.get("ingredient") not in self.data["ingredients"] or other["ingredient"] == ingredient:
                raise KitchenError("Choose a different ingredient to use instead.")
        if new is not None:
            item = self.new_ingredient(new)
            ingredient = item["id"]
            self.data["ingredients"][ingredient] = item
        elif ingredient not in self.data["ingredients"]:
            raise KitchenError("Choose an ingredient from the list, or add it as a new one.")
        line: Data = {"ingredient": ingredient, "qty": qty, "as_written": wording.strip() or None, "checked": False}
        if other is not None:
            self._make_choice(recipe, other, line)
        recipe["lines"].append(line)
        self._by_hand(recipe, "lines")
        self.changed(recipes=True)

    def _make_choice(self, recipe: Data, line: Data, other: Data) -> None:
        """Turn two lines into versions of the same thing. The one that was there stays the usual one."""
        items = self.data["ingredients"]
        if (found := rules.split_choice(line.get("choice"))) is None:
            item = items[line["ingredient"]]
            group = "Meat" if item.get("category") == "Meat" else item["name"].split(",")[0]
            taken = {entry["group"] for entry in rules.choices(recipe)}
            group = item["name"] if group in taken else group
            found = (group.replace(":", ""), _option_name(item))
            line.update(choice=": ".join(found), usual=True)
        names = {option["name"] for entry in rules.choices(recipe) if entry["group"] == found[0] for option in entry["options"]}
        name = _option_name(items[other["ingredient"]])
        if name in names:
            name = items[other["ingredient"]]["name"].replace(":", "")
        if name in names:
            raise KitchenError(f"{name} is already one of the choices.")
        other.update(choice=f"{found[0]}: {name}", usual=False)

    @callback
    def make_usual(self, recipe_id: str, index: int, ingredient: str | None) -> None:
        """Buy this version when nobody picks one."""
        lines, index = self._line(recipe_id, index, ingredient)
        if (found := rules.split_choice(lines[index].get("choice"))) is None:
            raise KitchenError("There is nothing to choose between there.")
        for line in lines:
            if (other := rules.split_choice(line.get("choice"))) and other[0] == found[0]:
                line["usual"] = other == found
        self._by_hand(self._recipe(recipe_id), "lines")
        self.changed(recipes=True)

    @callback
    def remove_line(self, recipe_id: str, index: int, ingredient: str | None) -> None:
        """Take an ingredient off a recipe's shopping side."""
        lines, index = self._line(recipe_id, index, ingredient)
        del lines[index]
        rules.tidy_choices(self._recipe(recipe_id))
        self._by_hand(self._recipe(recipe_id), "lines")
        self.changed(recipes=True)

    @callback
    def ignore_missing(self, recipe_id: str, wording: str) -> None:
        """Say that something in the recipe's list never needs buying."""
        recipe = self._recipe(recipe_id)
        if wording not in (recipe.get("written") or []):
            raise KitchenError("That ingredient is no longer in the recipe.")
        recipe["ignored"] = sorted({*(recipe.get("ignored") or []), wording})
        self.changed()

    @callback
    def edit_line(self, recipe_id: str, index: int, ingredient: str | None, qty: float | None, checked: bool | None) -> None:
        """Correct one shopping amount, or say it is right as it is."""
        lines, index = self._line(recipe_id, index, ingredient)
        if qty is not None:
            lines[index]["qty"] = _positive(qty, "The amount")
            lines[index]["checked"] = True
            lines[index].pop("ask", None)
        if checked is not None:
            lines[index]["checked"] = checked
            if checked:
                lines[index].pop("ask", None)
        self._by_hand(self._recipe(recipe_id), "lines")
        self.changed(recipes=True)

    # What an AI app did

    @staticmethod
    def _by_hand(recipe: Data, field: str) -> None:
        """Someone changed this themselves, so undoing the AI app's change must leave it alone."""
        if review := recipe.get("review"):
            review["before"].pop(field, None)

    @callback
    def review(self, recipe_id: str, action: str) -> None:
        """Say that an AI app's recipe is right, put the old version back, or remove a recipe it added."""
        recipe = self._recipe(recipe_id)
        if (review := recipe.get("review")) is None:
            raise KitchenError("Someone already looked at that one.")
        if action == "undo" and review["new"]:
            self._remove_added(recipe)
        else:
            if action == "undo":
                recipe.update(review["before"])
            del recipe["review"]
        self.changed(recipes=True)

    def _remove_added(self, recipe: Data) -> None:
        """Remove a recipe an AI app added and nobody has used."""
        meals = [meal for meal in self.data["meals"].values() if meal.get("recipe") == recipe["id"]]
        if any(entry["recipe"] == recipe["id"] for entry in self.data["extra"]["recipes"]):
            raise KitchenError("It's on the extra shopping list. Take it off there first.")
        for meal in meals:
            if meal["slot"] not in rules.EFFORTS or meal.get("cooked"):
                raise KitchenError(f"It's a picked dinner for {meal['day']} in the week of {meal['week']}. Take it off that day first.")
        for meal in meals:
            del self.data["meals"][meal["id"]]
        del self.data["recipes"][recipe["id"]]
        if recipe.get("photo"):
            photos.async_remove(self.hass, recipe["photo"])
        used = {line.get("ingredient") for other in self.data["recipes"].values() for line in other["lines"]}
        for key in recipe["review"]["items"]:
            if key not in used:
                self.data["ingredients"].pop(key, None)

    @callback
    def learn_size(self, week: str, ingredient_id: str) -> None:
        """Use the package that was in the cart for later lists, starting next week."""
        lines = (self.data["carts"].get(week) or {}).get("lines", [])
        size = next((line["learn"] for line in lines if line["ingredient"] == ingredient_id and line["learn"]), None)
        if size is None or ingredient_id not in self.data["ingredients"]:
            raise KitchenError("That package is no longer in the cart report.")
        self.data["sizes"][ingredient_id] = dict(size)
        self.changed()

    # In and out

    @callback
    def import_file(self, incoming: Data, replace: bool) -> dict[str, int]:
        """Load a kitchen file, or add recipe text from one. All of it or none of it."""
        if incoming.get("format") == TEXT_FORMAT:
            return self._add_text(incoming)
        if self.data["recipes"] and not replace:
            raise KitchenError("There are recipes here already.")
        fresh = _read_file(incoming, self.this_week())
        # What is on the calendar was put there by this kitchen, whatever file is loaded.
        fresh["calendar"] = self.data["calendar"]
        # The record of what AI apps were told to do, and deleted recipes, aren't part of a file.
        fresh["orders"], fresh["trash"] = self.data["orders"], self.data["trash"]
        fresh["settings"] = {**self.data["settings"], **fresh["settings"]}
        self.data = fresh
        self.changed(recipes=True)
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
        self.changed()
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
            "carts": self.data["carts"],
            "sizes": self.data["sizes"],
            "extra": self.data["extra"],
            "settings": self.data["settings"],
        }


def _positive(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise KitchenError(f"{what} must be more than zero.")
    return value


def _option_name(item: Data) -> str:
    """What to call an ingredient when it's one of several: “Venison, ground” is just Venison."""
    name = item["name"].replace(":", "")
    if item.get("category") == "Meat" and "sausage" not in name.lower():
        return next((meat for meat in ("Venison", "Beef", "Turkey", "Lamb", "Pork", "Chicken") if meat.lower() in name.lower()), name)
    return name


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
            clean["photo"] = photos.clean_id(recipe.get("photo"))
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
                        **({"ask": str(line["ask"])} if line.get("ask") else {}),
                        **({"choice": ": ".join(found), "usual": bool(line.get("usual"))} if (found := rules.split_choice(line.get("choice"))) else {}),
                    }
                )
            rules.tidy_choices(clean)
            fresh["recipes"][str(recipe["id"])] = clean
        for meal in incoming.get("meals", []):
            if meal["day"] not in rules.DAYS or meal["slot"] not in rules.SLOTS:
                raise KitchenError(f"{meal['title']} has a day or place that isn't known.")
            if meal.get("recipe") and meal["recipe"] not in fresh["recipes"]:
                raise KitchenError(f"{meal['title']} points to a recipe that isn't in the file.")
            fresh["meals"][str(meal["id"])] = {key: value for key, value in meal.items() if key in MEAL_FIELDS}
        for key in ("approvals", "carts", "sizes"):
            fresh[key] = dict(incoming.get(key) or {})
        fresh["settings"] = {key: value for key, value in dict(incoming.get("settings") or {}).items() if key in products.SETTINGS}
        extra = incoming.get("extra") or _no_extra()
        fresh["extra"] = _no_extra([dict(run) for run in extra["past"]])
        fresh["extra"]["house"] = {key: dict(said) for key, said in extra["house"].items() if key in fresh["ingredients"]}
        for entry in extra["recipes"]:
            if entry["recipe"] not in fresh["recipes"]:
                raise KitchenError("The extra shopping list has a recipe that isn't in the file.")
            fresh["extra"]["recipes"].append({"id": str(entry["id"]), "recipe": entry["recipe"], "servings": _number(entry.get("servings"), "Servings"), "picks": [str(pick) for pick in entry.get("picks") or []]})
        products.catch_up(fresh)
    except (KeyError, TypeError, AttributeError) as err:
        raise KitchenError(f"The file is missing something it needs ({err}). Nothing was changed.") from err
    return fresh
