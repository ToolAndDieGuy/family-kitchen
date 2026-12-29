"""What an AI app may do with the kitchen, and what it is told.

It can read, add and correct recipes, suggest dinners, look up what the store sells
and report a store cart. It picks a dinner, approves a list, makes a Favorite or changes
a brand only on the word of someone in the family, which is written down. There is no way
from here to delete a recipe, tick off the pantry or mark a change as checked. Those are
for people, on the pages. Everything it adds or changes is marked until someone
in the family has looked at it, and a change can be undone.
"""

from __future__ import annotations

import copy
from datetime import date, timedelta
import difflib
from typing import Any

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from . import cart, products, quantity, rules
from .rules import Data
from .store import Kitchen, KitchenError, _new_id, _positive

TO_TRY = "To try"
DETAILS = ("name", "servings", "effort", "meal_types", "protein", "total_time", "about", "source", "source_link", "pairs_with", "steps", "notes")
LABELS = {
    "name": "Name", "servings": "Servings", "effort": "Effort", "meal_types": "Meals", "protein": "Protein", "total_time": "Time",
    "about": "Description", "source": "Source", "source_link": "Link", "pairs_with": "Goes well with", "steps": "Steps", "notes": "Notes",
}  # fmt: skip
OPTIONS_A_DAY = 3
WEEKS_AHEAD = 2
ORDERS_KEPT = 50
QUEUE = 40


class Assistant:
    """The kitchen, as an AI app sees it."""

    def __init__(self, kitchen: Kitchen) -> None:
        """Initialize."""
        self.kitchen = kitchen

    @property
    def data(self) -> Data:
        """The kitchen's data."""
        return self.kitchen.data

    def _find(self, kind: str, text: str) -> Data:
        """A recipe or ingredient by its exact name or ID. Never a guess."""
        rows = self.data[kind]
        if text in rows:
            return rows[text]
        wanted = " ".join(text.lower().split())
        hits = [row for row in rows.values() if " ".join(row["name"].lower().split()) == wanted]
        if len(hits) == 1:
            return hits[0]
        what = "recipe" if kind == "recipes" else "ingredient"
        if hits:
            raise KitchenError(f"There are {len(hits)} {kind} called “{text}”. Use the ID: {', '.join(row['id'] for row in hits)}.")
        names = {row["name"].lower(): row["name"] for row in rows.values()}
        near = difflib.get_close_matches(wanted, names, 5, 0.5)
        near += [name for name in names if wanted in name and name not in near][:5]
        close = f" Close names: {', '.join(names[name] for name in near[:6])}." if near else ""
        raise KitchenError(f"No {what} is called “{text}”.{close}")

    # Reading

    def plan(self, week: str | None) -> Data:
        """A week's dinners, day by day, and what was eaten lately."""
        week = week or self.data["shopping_week"]
        meals = sorted((meal for meal in self.data["meals"].values() if meal["week"] == week and not meal.get("moved_to")), key=rules.meal_order)
        days = []
        for index, day in enumerate(rules.DAYS):
            here = [meal for meal in meals if meal["day"] == day and meal["slot"] != rules.LEFTOVERS]
            days.append(
                {
                    "day": day,
                    "date": (date.fromisoformat(week) + timedelta(days=index)).isoformat(),
                    "picked": [self._meal(meal) for meal in here if meal["slot"] in (rules.CONFIRMED, rules.CARRY)],
                    "options": [self._meal(meal) for meal in here if meal["slot"] in rules.EFFORTS],
                }
            )
        current = rules.shopping_list(self.data, week)
        since = (date.fromisoformat(week) - timedelta(weeks=5)).isoformat()
        lately = [
            {"week": meal["week"], "dinner": self._title(meal), "cooked": bool(meal.get("cooked")), "rating": meal.get("rating")}
            for meal in sorted(self.data["meals"].values(), key=lambda meal: (meal["week"], rules.meal_order(meal)))
            if since <= meal["week"] < week and meal["slot"] == rules.CONFIRMED and meal["type"] != rules.LEFTOVERS
        ]
        return {
            "week": week,
            "today": dt_util.now().date().isoformat(),
            "current_shopping_week": self.data["shopping_week"],
            "servings_we_eat": products.setting(self.data, "servings"),
            "days": days,
            "nights_without_a_dinner": [day["day"] for day in days if not day["picked"]],
            "left_over_from_picked_dinners": [
                {"ingredient": line["name"], "amount": line["left"], "unit": line["unit"], "keeps": self.data["ingredients"][line["ingredient"]].get("keeps")}
                for line in current["buy"]
                if line["left"] > 0 and not line["staple"]
            ],
            "estimated_cost": self._estimate(current["buy"]),
            "eaten_lately": lately,
            "list": self._list_status(week),
        }

    def _title(self, meal: Data) -> str:
        recipe = self.data["recipes"].get(meal.get("recipe") or "")
        return recipe["name"] if recipe else meal["title"]

    def _meal(self, meal: Data) -> Data:
        recipe = self.data["recipes"].get(meal.get("recipe") or "")
        out = {"dinner": self._title(meal), "effort": meal["slot"] if meal["slot"] in rules.EFFORTS else (recipe or {}).get("effort")}
        if meal["slot"] in (rules.CONFIRMED, rules.CARRY):
            out |= {"cooked": bool(meal.get("cooked")), "rating": meal.get("rating"), "moving_to_next_week": meal["slot"] == rules.CARRY, "already_bought": bool(meal.get("already_bought"))}
        if recipe and recipe.get("servings"):
            out["times_the_recipe"] = round(rules.batches_of(self.data, meal) or 1, 2)
        if found := self._choices_of(recipe, meal.get("picks")):
            out["choices"] = found
        if meal.get("why"):
            out["why"] = meal["why"]
        return out

    def _estimate(self, lines: list[Data]) -> Data:
        """What a list comes to, and what that leaves out."""
        money = products.money(self.data, lines, self.kitchen.today())
        return {"total": money["total"], "without_a_price": money["unpriced"], "price_is_old": money["stale"], "oldest_price": money["oldest"]}

    def recipes(self, search: str | None, meal_type: str | None, tier: str | None, effort: str | None, with_ingredients: bool) -> Data:
        """Recipes in short. A search looks at names, protein and ingredients."""
        past = rules.history(self.data)
        words = (search or "").lower().split()
        out = []
        for recipe in sorted(self.data["recipes"].values(), key=lambda recipe: recipe["name"].lower()):
            items = [self.data["ingredients"][line["ingredient"]] for line in recipe["lines"] if line.get("ingredient") in self.data["ingredients"]]
            text = " ".join([recipe["name"], recipe.get("protein") or "", *(item["name"] for item in items)]).lower()
            if not all(word in text for word in words) or (meal_type and meal_type not in (recipe.get("meal_types") or [])) or (tier and recipe.get("tier") != tier) or (effort and recipe.get("effort") != effort):
                continue
            row = {key: recipe.get(key) for key in ("name", "tier", "effort", "meal_types", "protein", "total_time", "servings")}
            if seen := past.get(recipe["id"]):
                row["history"] = seen
            if cost := self.kitchen.costs.get(recipe["id"]):
                row["food_costs"] = {"total": cost["total"], "per_serving": round(cost["total"] / recipe["servings"], 2) if recipe.get("servings") else None, "without_a_price": cost["unpriced"]}
            if fix := self._to_fix(recipe):
                row["to_fix"] = len(fix)
            if with_ingredients:
                row["ingredients"] = sorted({item["name"] for item in items if not item.get("staple")})
            out.append(row)
        return {"count": len(out), "recipes": out}

    def recipe(self, name: str) -> Data:
        """One recipe in full. Shopping lines are numbered for correct_recipe."""
        recipe = self._find("recipes", name)
        lines = []
        for index, line in enumerate(recipe["lines"], 1):
            item = self.data["ingredients"].get(line.get("ingredient") or "", {})
            lines.append({"line": index, "item": item.get("name"), "qty": line.get("qty"), "unit": item.get("unit"), "wording": line.get("as_written"), **({"choice": line["choice"], "usual": bool(line.get("usual"))} if line.get("choice") else {})})
        return {
            **{key: recipe.get(key) for key in ("id", *DETAILS, "tier", "batch", "nutrition")},
            "ingredients_as_written": recipe.get("written") or [],
            "shopping_lines": lines,
            "choices": [{key: value for key, value in choice.items() if key != "buying"} for choice in self._choices_of(recipe)],
            "has_photo": bool(recipe.get("photo")),
            "to_fix": self._to_fix(recipe),
            "history": rules.history(self.data).get(recipe["id"]),
        }

    def _to_fix(self, recipe: Data) -> list[str]:
        """Everything that would make this recipe shop wrong."""
        out = []
        if not recipe.get("servings"):
            out.append("It doesn't say how many it serves. Ask the family, don't guess.")
        if not recipe["lines"]:
            out.append("Nothing on it can be shopped for yet.")
        for index, line in enumerate(recipe["lines"], 1):
            item = self.data["ingredients"].get(line.get("ingredient") or "")
            if item and line.get("qty") is None and not item.get("staple"):
                out.append(f"Line {index}, {item['name']}, has no amount.")
        out += [f"Line {warning['line'] + 1}: {warning['text']}" for warning in self.kitchen.warnings.get(recipe["id"], [])]
        out += [f"“{text}” is in the recipe, but no shopping line covers it." for text in rules.missing_lines(self.data, recipe)]
        return out

    def ingredients(self, search: str | None) -> Data:
        """What the shopping side knows. Every word of the search has to be in the name."""
        words = (search or "").lower().split()
        rows = sorted(self.data["ingredients"].values(), key=lambda item: item["name"].lower())
        out = [
            {"item": item["name"], "unit": item["unit"], "package": item.get("package"), "package_holds": item.get("package_size"), "brand": products.brand_of(self.data, item), "always_in_the_house": bool(item.get("staple")), "aisle": item.get("category")}
            for item in rows
            if all(word in item["name"].lower() for word in words)
        ]
        return {"count": len(out), "ingredients": out, "units": list(rules.UNITS), "aisles": list(rules.CATEGORIES)}

    def _list_status(self, week: str) -> str:
        approval = self.data["approvals"].get(week)
        if approval is None:
            return "not approved"
        return "changed since it was approved" if rules.changes(approval["list"], rules.shopping_list(self.data, week)) else "approved"

    def shopping_list(self, week: str | None) -> Data:
        """The approved list. Without a standing approval there is nothing to shop from."""
        week = week or self.data["shopping_week"]
        current = rules.shopping_list(self.data, week)
        status = self._list_status(week)
        out: Data = {"week": week, "status": status}
        if status == "approved":
            approval = self.data["approvals"][week]
            out |= {
                "approved_by": approval["by"],
                "approved_at": approval["at"],
                "buy": [
                    {
                        "item": line["name"], "packages": line["packages"], "package": line["package"], "aisle": line["category"],
                        "brand": line.get("brand") or products.brand_of(self.data, self.data["ingredients"].get(line["ingredient"], {})),
                        **({"products": [{key: product[key] for key in ("brand", "product", "size", "count")} for product in line["products"]]} if line.get("products") else {}),
                        "dinners_need": f"{quantity.plain(line['need'])} {line['unit']}", "have": line["on_hand"],
                        "package_size_is_a_guess": not line["size_checked"], "for": sorted({use["title"] for use in line["uses"]}),
                        **({"buy_it_whole": f"In one piece, not {rules.said_forms(line, amounts=False)}. They grate it themselves."} if line.get("forms") else {}),
                    }
                    for line in approval["list"]["buy"]
                ],
                "estimated_cost": self._estimate(current["buy"]),
                "next": "Fill the store cart from this list, in the brand it names. Where it names products, buy those products and counts. Then call report_cart with what the store's page shows for every item, prices included. Never check out.",
            }  # fmt: skip
            return out
        if status != "not approved":
            out["changes"] = rules.changes(self.data["approvals"][week]["list"], current)
        # What someone approves has to be the list they were shown, so the code goes with exactly this list.
        out["list_code"] = current["fingerprint"]
        out["next"] = "Don't shop yet. Show the family fix_first, check_first, the draft and what is assumed to be in the house. If one of them then tells you to approve it, use approve_list with this list_code. They can also approve it on the Groceries page."
        out["check_first"] = [
            f"{notice['title']}: " + " ".join([*(["Nobody has checked this recipe since it was added or changed."] if notice["review"] else []), *(f"{text} isn't on the list." for text in notice["missing"]), *notice["amounts"]])
            for notice in self.kitchen.list_view(week)["list"]["notices"]
        ]
        out["assumed_in_the_house"] = [line["name"] for line in current["have"] if line["have_it"]]
        out["fix_first"] = [f"{problem['title']}: {problem['text']}" for problem in current["problems"]]
        out["draft_to_talk_about_only"] = [f"{line['name']}: {rules.asked(line)}" + (f", ${line['cost']:.2f}" if line["cost"] is not None else "") for line in current["buy"]]
        out["estimated_cost"] = self._estimate(current["buy"])
        return out

    # Recipes

    def _new_items(self, wanted: list[Data]) -> dict[str, Data]:
        """New ingredients for the shopping side, checked but not saved yet."""
        out: dict[str, Data] = {}
        for new in wanted:
            item = self.kitchen.new_ingredient(new)
            if any(item["name"].lower() == other["name"].lower() for other in out.values()):
                raise KitchenError(f"{item['name']} is in new_items twice.")
            near = difflib.get_close_matches(item["name"].lower(), [row["name"].lower() for row in self.data["ingredients"].values()], 1, 0.85)
            if near and not new.get("really_new"):
                known = next(row["name"] for row in self.data["ingredients"].values() if row["name"].lower() == near[0])
                raise KitchenError(f"“{item['name']}” looks like {known}, which is already there. Use that one, or set really_new if it's a different thing.")
            says = cart.package_holds(item["package"], item["unit"], None, 0)
            if says and abs(says / item["package_size"] - 1) > quantity.TOLERANCE:
                raise KitchenError(f"{item['name']}: “{item['package']}” is {quantity.plain(says)} {item['unit']}, but package_holds says {quantity.plain(item['package_size'])}.")
            # It's new, so it can't be in the house yet, staple or not.
            item["have_it"] = False
            item["first_time"] = True
            out[item["id"]] = item
        return out

    def _line(self, entry: Data, fresh: dict[str, Data]) -> Data | None:
        """One shopping line from an ingredient, or nothing for one that isn't bought."""
        wording = " ".join(entry["wording"].split())
        if not wording:
            raise KitchenError("Every ingredient needs the recipe's own wording.")
        choice = self._choice(entry)
        if not entry.get("item"):
            if choice:
                raise KitchenError(f"“{wording}” is one of a choice, so it needs an item.")
            return None
        wanted = entry["item"].strip().lower()
        item = next((row for row in fresh.values() if row["name"].lower() == wanted), None) or self._find("ingredients", entry["item"])
        qty = entry.get("qty")
        if qty is None:
            qty = quantity.from_wording(wording, item["unit"])
            if qty is None and not item.get("staple"):
                raise KitchenError(f"“{wording}” can't be turned into {item['unit']} for {item['name']}. Give qty in {item['unit']}.")
        else:
            qty = _positive(qty, f"The amount of {item['name']}")
        return {"ingredient": item["id"], "qty": qty, "as_written": wording, "checked": False, **choice}

    @staticmethod
    def _choice(entry: Data) -> Data:
        """The either/or part of an ingredient, as it's stored on a line."""
        if not entry.get("choice"):
            if entry.get("usual"):
                raise KitchenError("usual only goes with a choice.")
            return {}
        if (found := rules.split_choice(entry["choice"])) is None:
            raise KitchenError(f"“{entry['choice']}” has to look like 'Meat: Venison': what the choice is about, then this version.")
        return {"choice": ": ".join(found), "usual": bool(entry.get("usual"))}

    @staticmethod
    def _check_choices(lines: list[Data]) -> None:
        """Every choice needs two versions and one usual one, or the list could buy both or neither."""
        for group in rules.choices({"lines": lines}):
            names = [option["name"] for option in group["options"]]
            if len(names) < 2:
                raise KitchenError(f"{group['group']} has only one version ({names[0]}). Give every version its own ingredient, or leave out choice.")
            usual = {line["choice"] for line in lines if line.get("usual") and line.get("choice", "").startswith(f"{group['group']}: ")}
            if len(usual) != 1:
                raise KitchenError(f"Set usual on exactly one version of {group['group']}: {', '.join(names)}. That one is bought when nobody picks.")

    @staticmethod
    def _choices_of(recipe: Data | None, picks: list[str] | None = None) -> list[Data]:
        """A recipe's choices in words."""
        return [
            {
                "choice": group["group"],
                "versions": [option["name"] for option in group["options"]],
                "usual": next((option["name"] for option in group["options"] if option["usual"]), None),
                "buying": [option["name"] for option in group["options"] if option["share"]],
            }
            for group in rules.choices(recipe, picks)
        ]

    def _check_name(self, name: str, own: str | None = None) -> str:
        name = " ".join(name.split())
        if not name:
            raise KitchenError("Give the recipe a name.")
        for other in self.data["recipes"].values():
            if other["name"].lower() == name.lower() and other["id"] != own:
                raise KitchenError(f"{other['name']} is already in the recipe book. Use correct_recipe to change it.")
        return name

    def _category(self, name: str) -> str:
        """A meal category the family uses. New ones are theirs to add."""
        known = dict.fromkeys([*rules.MEALS, *(meal for recipe in self.data["recipes"].values() for meal in recipe.get("meal_types") or [])])
        if (found := next((meal for meal in known if meal.lower() == name.strip().lower()), None)) is None:
            raise KitchenError(f"There is no meal category “{name}”. Use one of: {', '.join(known)}.")
        return found

    def _details(self, given: Data) -> Data:
        """The plain facts of a recipe, tidied."""
        out = {key: given[key] for key in DETAILS if key in given}
        if out.get("servings") is not None:
            out["servings"] = _positive(out["servings"], "Servings")
        if "meal_types" in out:
            out["meal_types"] = list(dict.fromkeys(self._category(name) for name in out["meal_types"]))
        for key in ("steps", "notes"):
            if key in out:
                out[key] = [text.strip() for text in out[key] if text.strip()]
        if out.get("source_link") and not out["source_link"].lower().startswith(("https://", "http://")):
            raise KitchenError("source_link has to be a web address.")
        return out

    @callback
    def add_recipe(self, given: Data, by: str) -> Data:
        """Add a recipe to try. All of it or none of it."""
        name = self._check_name(given["name"])
        fresh = self._new_items(given.get("new_items") or [])
        entries = given["ingredients"]
        lines = [line for entry in entries if not entry["wording"].startswith("# ") and (line := self._line(entry, fresh))]
        self._check_choices(lines)
        # Cooks read one version. The others are offered when the dinner is planned.
        spare = {" ".join(entry["wording"].split()) for entry in entries if entry.get("choice") and not entry.get("usual")} - {line["as_written"] for line in lines if line.get("usual") or not line.get("choice")}
        written = list(dict.fromkeys(text for entry in entries if (text := " ".join(entry["wording"].split())) not in spare or entry["wording"].startswith("# ")))
        used = {line["ingredient"] for line in lines}
        if unused := [item["name"] for key, item in fresh.items() if key not in used]:
            raise KitchenError(f"No ingredient uses these new_items: {', '.join(unused)}.")
        key = _new_id()
        recipe: Data = {
            "id": key, "servings": None, "batch": None, "effort": None, "tier": given.get("tier") or TO_TRY, "meal_types": ["Dinner"], "protein": None, "total_time": None,
            "source": None, "source_link": None, "pairs_with": None, "nutrition": {}, "notion_url": None, "about": None, "steps": [], "notes": [], "photo": None,
            **self._details(given), "name": name, "lines": lines, "written": written,
            "review": {"by": by, "at": dt_util.utcnow().isoformat(), "new": True, "what": [], "before": {}, "items": list(fresh)},
        }  # fmt: skip
        self.data["ingredients"].update(fresh)
        self.data["recipes"][key] = recipe
        self.kitchen.changed(recipes=True)
        return self._saved(recipe, f"Added to “{recipe['tier']}”.")

    def _saved(self, recipe: Data, text: str) -> Data:
        fix = self._to_fix(recipe)
        lines = self.recipe(recipe["id"])["shopping_lines"]
        return {
            "saved": True,
            "recipe": recipe["name"],
            "result": f"{text} The family sees it marked as not checked yet.",
            "to_fix": fix,
            "shopping_lines": lines,
            "next": "Compare every shopping line with the recipe you were given. " + ("Use correct_recipe for what is in to_fix, and ask the family about anything you can't read." if fix else "If one is off, use correct_recipe."),
        }

    @callback
    def correct_recipe(self, given: Data, by: str) -> Data:
        """Change parts of a recipe. The old version is kept until someone has looked."""
        recipe = self._find("recipes", given["recipe"])
        # Work on a copy, so a mistake halfway through changes nothing.
        after = copy.deepcopy(recipe)
        fresh = self._new_items(given.get("new_items") or [])
        what: list[str] = []
        details = self._details({key: value for key, value in (given.get("details") or {}).items()})
        if "name" in details:
            details["name"] = self._check_name(details["name"], recipe["id"])
        for key, value in details.items():
            if after.get(key) != value:
                short = isinstance(value, (str, int, float)) and key not in ("about", "source_link")
                what.append(f"{LABELS[key]}: {self._show(after.get(key))} → {self._show(value)}" if short else f"{LABELS[key]} rewritten")
                after[key] = value
        self._correct_lines(after, given, fresh, what)
        if "ingredients_as_written" in given:
            written = [" ".join(text.split()) for text in given["ingredients_as_written"] if text.strip()]
            if written != (after.get("written") or []):
                after["written"] = written
                what.append("Ingredient list rewritten")
        if not what:
            raise KitchenError("Nothing would change. The recipe already says that.")
        used = {line.get("ingredient") for line in after["lines"]}
        if unused := [item["name"] for key, item in fresh.items() if key not in used]:
            raise KitchenError(f"No ingredient uses these new_items: {', '.join(unused)}.")
        old = recipe.get("review") or {}
        before = dict(old.get("before") or {})
        if not old.get("new"):
            for key in (*DETAILS, "lines", "written"):
                if after.get(key) != recipe.get(key):
                    before.setdefault(key, recipe.get(key))
        after["review"] = {
            "by": by, "at": dt_util.utcnow().isoformat(), "new": bool(old.get("new")), "what": [*(old.get("what") or []), *what],
            "before": before, "items": [*(old.get("items") or []), *fresh],
        }  # fmt: skip
        self.data["ingredients"].update(fresh)
        self.data["recipes"][recipe["id"]] = after
        self.kitchen.changed(recipes=True)
        return self._saved(after, "Corrected.")

    @staticmethod
    def _show(value: Any) -> str:
        if value is None or value == "":
            return "nothing"
        return quantity.plain(value) if isinstance(value, (int, float)) else str(value)

    def _correct_lines(self, after: Data, given: Data, fresh: dict[str, Data], what: list[str]) -> None:
        """Change, remove and add shopping lines on the copy."""
        lines, written = after["lines"], list(after.get("written") or [])
        names = {**self.data["ingredients"], **fresh}

        def at(change: Data) -> int:
            index = change["line"] - 1
            if not 0 <= index < len(lines):
                raise KitchenError(f"There is no line {change['line']}. Read the recipe again.")
            name = names.get(lines[index].get("ingredient") or "", {}).get("name")
            if (name or "").lower() != change["item"].strip().lower():
                raise KitchenError(f"Line {change['line']} is {name or 'not matched to an ingredient'}, not {change['item']}. Read the recipe again.")
            return index

        for change in given.get("change_lines") or []:
            index = at(change)
            line = lines[index]
            item = names[line["ingredient"]]
            wording = " ".join((change.get("wording") or line.get("as_written") or "").split())
            if change.get("new_item"):
                item = names[self._line({"wording": wording or "x", "item": change["new_item"], "qty": change.get("qty")}, fresh)["ingredient"]]  # type: ignore[index]
            if change.get("qty") is not None:
                qty = _positive(change["qty"], f"The amount of {item['name']}")
            elif change.get("wording") or change.get("new_item"):
                qty = quantity.from_wording(wording, item["unit"])
                if qty is None:
                    raise KitchenError(f"“{wording}” can't be turned into {item['unit']} for {item['name']}. Give qty in {item['unit']}.")
            elif "choice" in change or "usual" in change:
                qty = line.get("qty")
            else:
                raise KitchenError(f"Say what to change on line {change['line']}: qty, wording, new_item, choice or usual.")
            old = names[line["ingredient"]]
            had = {key: line[key] for key in ("choice", "usual") if key in line}
            choice = self._choice({**had, **{key: change[key] for key in ("choice", "usual") if key in change}})
            if choice != had:
                what.append(f"{old['name']}: {choice['choice'] + (', the usual one' if choice['usual'] else '')}" if choice else f"{old['name']}: no longer a choice")
            if (item["id"], qty, wording) == (line["ingredient"], line.get("qty"), line.get("as_written") or ""):
                lines[index] = {**{key: value for key, value in line.items() if key not in ("choice", "usual")}, **choice}
                continue
            was, now = f"{self._show(line.get('qty'))} {old['unit']}", f"{self._show(qty)} {item['unit']}"
            what.append(f"{old['name']}: {was} → {now}" if item is old and was != now else f"{old['name']}: “{line.get('as_written')}” → “{wording}”" if item is old else f"{old['name']}, {was} → {item['name']}, {now}")
            if line.get("as_written") in written and wording:
                written[written.index(line["as_written"])] = wording
            lines[index] = {"ingredient": item["id"], "qty": qty, "as_written": wording or None, "checked": False, **choice}
        gone = sorted({at(change) for change in given.get("remove_lines") or []}, reverse=True)
        for index in gone:
            line = lines.pop(index)
            what.append(f"{names.get(line.get('ingredient') or '', {}).get('name') or line.get('as_written')} taken off")
            if line.get("as_written") in written:
                written.remove(line["as_written"])
        if gone:
            rules.tidy_choices(after)
        for entry in given.get("add_ingredients") or []:
            wording = " ".join(entry["wording"].split())
            if line := self._line(entry, fresh):
                lines.append(line)
                item = names[line["ingredient"]]
                what.append(f"{item['name']} added: {self._show(line['qty'])} {item['unit']}" + (f" ({line['choice']})" if line.get("choice") else ""))
            elif wording not in written:
                what.append(f"“{wording}” added to the ingredient list, not to shopping")
            if wording not in written and (not line or not line.get("choice") or line["usual"]):
                written.append(wording)
        self._check_choices(lines)
        after["written"] = written

    # Dinners

    @callback
    def suggest(self, week: str, dinners: list[Data], by: str) -> Data:
        """Offer options for some days. Replaces the options on those days, never a picked dinner."""
        first = self.data["shopping_week"]
        last = (date.fromisoformat(first) + timedelta(weeks=WEEKS_AHEAD)).isoformat()
        if not first <= week <= last:
            raise KitchenError(f"Suggest dinners for a week from {first} to {last}.")
        today = dt_util.now().date().isoformat()
        by_day: dict[str, list[Data]] = {}
        for dinner in dinners:
            when = (date.fromisoformat(week) + timedelta(days=rules.DAYS.index(dinner["day"]))).isoformat()
            if when < today:
                raise KitchenError(f"{dinner['day']} {when} has already passed.")
            recipe = self._find("recipes", dinner["recipe"])
            here = by_day.setdefault(dinner["day"], [])
            if any(other["recipe"] is recipe for other in here):
                raise KitchenError(f"{recipe['name']} is suggested twice for {dinner['day']}.")
            here.append({"recipe": recipe, "picks": self._picks(recipe, dinner.get("choices")), "why": " ".join((dinner.get("why") or "").split()) or None})
        for day, here in by_day.items():
            if len(here) > OPTIONS_A_DAY:
                raise KitchenError(f"{day} has {len(here)} suggestions. {OPTIONS_A_DAY} is the most.")
        picked = {(meal["day"], meal.get("recipe")) for meal in self.data["meals"].values() if meal["week"] == week and meal["slot"] in (rules.CONFIRMED, rules.CARRY)}
        for key, meal in list(self.data["meals"].items()):
            # Food that is already bought stays on offer.
            if meal["week"] == week and meal["day"] in by_day and meal["slot"] in rules.EFFORTS and not meal.get("already_bought"):
                del self.data["meals"][key]
        fix: dict[str, list[str]] = {}
        for day, here in by_day.items():
            for option in here:
                recipe = option["recipe"]
                if (day, recipe["id"]) in picked:
                    continue
                slot = recipe.get("effort") if recipe.get("effort") in rules.EFFORTS else "Medium"
                key = _new_id()
                self.data["meals"][key] = {
                    "id": key, "week": week, "day": day, "slot": slot, "option": slot, "type": "Cook", "title": recipe["name"], "recipe": recipe["id"],
                    "servings": None, "already_bought": False, "carried": False, "cooked": False, "rating": None, "why": option["why"], "by": by,
                    **({"picks": option["picks"]} if option["picks"] else {}),
                }  # fmt: skip
                if found := self._to_fix(recipe):
                    fix[recipe["name"]] = found
        self.kitchen.changed()
        where = "They are on the Dinners page now." if week == first else f"They show on the Dinners page under “Look at next week”, and become the plan once someone starts the week of {week}."
        return {"saved": True, "week": week, "days": {day: [option["recipe"]["name"] for option in here] for day, here in by_day.items()}, "recipes_to_fix": fix, "next": f"{where} Suggestions aren't on the shopping list until someone in the family picks them."}

    # On the family's word

    def _note(self, by: str, order: Data, did: str) -> None:
        """Write down who asked for what, for the family to look back on."""
        log = self.data.setdefault("orders", [])
        log.insert(0, {"at": dt_util.utcnow().isoformat(), "by": by, "asked_by": order["asked_by"], "words": order["their_words"], "did": did})
        del log[ORDERS_KEPT:]

    def _dinner(self, week: str, day: str, recipe: Data | None, slots: tuple[str, ...], what: str) -> Data:
        """The one dinner that is meant."""
        here = [meal for meal in self.data["meals"].values() if meal["week"] == week and meal["day"] == day and meal["slot"] in slots and not meal.get("moved_to")]
        if recipe is not None:
            here = [meal for meal in here if meal.get("recipe") == recipe["id"]]
        if len(here) != 1:
            said = f"{recipe['name']} isn't {what}" if recipe else f"There isn't exactly one picked dinner ({len(here)} found), so say which recipe,"
            raise KitchenError(f"{said} on {day} in the week of {week}. Read get_plan again.")
        return here[0]

    def _change(self, week: str, change: Data) -> str:
        """One change to one dinner. Answers with what was done."""
        do, day = change["do"], change["day"]
        recipe = self._find("recipes", change["recipe"]) if change.get("recipe") else None
        picked = (rules.CONFIRMED, rules.CARRY)
        kitchen = self.kitchen
        if do == "pick":
            if recipe is None:
                raise KitchenError("Say which recipe to pick.")
            picks = self._picks(recipe, change.get("choices"))
            if any(meal["week"] == week and meal["day"] == day and meal["slot"] in picked and meal.get("recipe") == recipe["id"] and not meal.get("moved_to") for meal in self.data["meals"].values()):
                raise KitchenError(f"{recipe['name']} is already picked for {day}.")
            offered = [meal for meal in self.data["meals"].values() if meal["week"] == week and meal["day"] == day and meal["slot"] in rules.EFFORTS and meal.get("recipe") == recipe["id"]]
            if offered:
                key = offered[0]["id"]
                kitchen.meal(key, "confirm")
            else:
                others = [meal for meal in self.data["meals"].values() if meal["week"] == week and meal["day"] == day and meal["slot"] == rules.CONFIRMED and not meal.get("moved_to")]
                if others and not change.get("beside_the_other"):
                    raise KitchenError(f"{day} already has {self._title(others[0])}. Unpick that one first, or set beside_the_other if they want both.")
                key = kitchen.add_meal(week, day, recipe["id"])
            meal = self.data["meals"][key]
            if picks:
                meal["picks"] = picks
            if change.get("servings") is not None:
                kitchen.meal(key, "servings", change["servings"])
            return f"{recipe['name']} picked for {day}"
        if do == "leftovers":
            kitchen.add_meal(week, day, None)
            return f"Leftovers on {day}"
        meal = self._dinner(week, day, recipe, picked, "a picked dinner")
        name = self._title(meal)
        if do == "unpick":
            kitchen.meal(meal["id"], "put_back")
            return f"{name} taken off {day}"
        if do == "carry_over":
            kitchen.meal(meal["id"], "carry_over")
            return f"{name} moves to next week"
        if do == "keep":
            if meal["slot"] != rules.CARRY:
                raise KitchenError(f"{name} isn't marked to move to next week.")
            meal["slot"] = rules.CONFIRMED
            return f"{name} stays in this week"
        if do == "move":
            if not change.get("to_day"):
                raise KitchenError(f"Say which day to move {name} to.")
            kitchen.meal(meal["id"], "move", change["to_day"])
            return f"{name} moved from {day} to {change['to_day']}"
        if do in ("cooked", "not_cooked"):
            kitchen.meal(meal["id"], "cooked", do == "cooked")
            if change.get("rating") and do == "cooked":
                kitchen.meal(meal["id"], "rate", change["rating"])
            return f"{name} marked {'cooked' if do == 'cooked' else 'not cooked'}" + (f", “{change['rating']}”" if change.get("rating") and do == "cooked" else "")
        if do == "servings":
            if change.get("servings") is None:
                raise KitchenError(f"Say how many servings of {name}.")
            kitchen.meal(meal["id"], "servings", change["servings"])
            return f"{name} for {quantity.plain(change['servings'])}"
        if meal.get("already_bought"):
            raise KitchenError(f"{name} is already bought.")
        found = self.data["recipes"].get(meal.get("recipe") or "")
        if not change.get("choices") or found is None:
            raise KitchenError(f"Say which choices to use for {name}.")
        picks = self._picks(found, change["choices"])
        groups = {rules.split_choice(pick)[0] for pick in picks}  # type: ignore[index]
        meal["picks"] = [*(pick for pick in meal.get("picks") or [] if (rules.split_choice(pick) or ("",))[0] not in groups), *picks]
        return f"{name}: {', '.join(picks)}"

    @callback
    def change_dinners(self, week: str | None, wanted: list[Data], order: Data, by: str) -> Data:
        """Pick, move and settle dinners the way someone asked. All of it or none of it."""
        week = week or self.data["shopping_week"]
        if week < self.data["shopping_week"] or week > rules.next_week(self.data["shopping_week"]):
            raise KitchenError(f"Only the week of {self.data['shopping_week']} and the one after it can be changed.")
        before = copy.deepcopy(self.data["meals"])
        try:
            did = [self._change(week, change) for change in wanted]
        except KitchenError:
            self.data["meals"] = before
            self.kitchen.take_back()
            self.kitchen.changed()
            raise
        self._note(by, order, "; ".join(did))
        self.kitchen.changed()
        return {"saved": True, "did": did, "list": self._list_status(week), "next": "Tell them what changed. If the list isn't approved, it has to be approved before anyone shops."}

    @callback
    def begin_week(self, week: str, leave: bool, order: Data, by: str) -> Data:
        """Start a week, once last week's dinners are settled."""
        old = self.data["shopping_week"]
        if week != rules.next_week(old) and week != self.kitchen.this_week():
            raise KitchenError(f"The week of {old} is the current one. Start the week of {rules.next_week(old)}.")
        loose = [self._title(meal) for meal in self.data["meals"].values() if meal["week"] == old and meal["slot"] == rules.CONFIRMED and meal["type"] != rules.LEFTOVERS and not meal.get("cooked")]
        if loose and not leave:
            raise KitchenError(f"These were picked but not marked cooked: {', '.join(loose)}. Ask about each one, then use change_dinners with cooked or carry_over. One that stays behind is bought again if it's picked later.")
        moved = self.kitchen.start_week(week)
        self._note(by, order, f"Started the week of {week}")
        self.kitchen.changed()
        return {"saved": True, "week": week, "carried_over": moved, "next": "Carried dinners keep their day of the week and aren't bought again. Move them with change_dinners if they said another day."}

    @callback
    def set_list(self, name: str, tier: str, order: Data, by: str) -> Data:
        """Put a recipe in Favorites, To try or Bulk."""
        recipe = self._find("recipes", name)
        if recipe.get("tier") == tier:
            raise KitchenError(f"{recipe['name']} is already in {tier}.")
        self._note(by, order, f"{recipe['name']}: {recipe.get('tier')} → {tier}")
        recipe["tier"] = tier
        self.kitchen.changed(recipes=True)
        return {"saved": True, "recipe": recipe["name"], "tier": tier}

    @callback
    def approve_list(self, week: str | None, code: str | None, take_back: bool, order: Data, by: str) -> Data:
        """Approve exactly the list someone was shown, on their word."""
        week = week or self.data["shopping_week"]
        name = "the extra list" if week == rules.EXTRA else f"the list for the week of {week}"
        if take_back:
            if week not in self.data["approvals"]:
                raise KitchenError(f"{name[0].upper()}{name[1:]} isn't approved.")
            self.kitchen.withdraw(week)
            self._note(by, order, f"Took back the approval of {name}")
            self.kitchen.changed()
            return {"saved": True, "status": "not approved"}
        if self._list_status(week) == "approved":
            raise KitchenError(f"{name[0].upper()}{name[1:]} is already approved.")
        if not code:
            raise KitchenError("Give the list_code from get_shopping_list, for the list they were shown.")
        if code != rules.shopping_list(self.data, week)["fingerprint"]:
            raise KitchenError("The list has changed since it was read, or that isn't its code. Read get_shopping_list again, show them the new list and ask again.")
        self.kitchen.approve(week, code, f"{order['asked_by']}, through {by}")
        self.data["approvals"][week]["words"] = order["their_words"]
        self._note(by, order, f"Approved {name}")
        self.kitchen.changed()
        return {"saved": True, **self.shopping_list(week)}

    @callback
    def shop_for(self, wanted: list[Data], add: bool, by: str) -> Data:
        """Put recipes on the extra list, for shopping outside the plan."""
        extra = self.data["extra"]
        if rules.EXTRA in self.data["approvals"]:
            raise KitchenError("The extra list is approved and being shopped. Someone in the family has to clear it, or take the approval back, on the Groceries page first.")
        entries = list(extra["recipes"]) if add else []
        for want in wanted:
            recipe = self._find("recipes", want["recipe"])
            picks = self._picks(recipe, want.get("choices"))
            servings = _positive(want["servings"], "Servings") if want.get("servings") is not None else None
            entries = [entry for entry in entries if entry["recipe"] != recipe["id"]]
            entries.append({"id": _new_id(), "recipe": recipe["id"], "servings": servings, "picks": picks})
        extra["recipes"] = entries
        self.kitchen.changed()
        out = self.shopping_list(rules.EXTRA)
        return {
            "saved": True,
            "recipes": [
                {"recipe": meal["title"], "servings": rules.servings_to_make(meal, self.data["recipes"][meal["recipe"]], products.setting(self.data, "servings")), "to_fix": self._to_fix(self.data["recipes"][meal["recipe"]])}
                for meal in rules.extra_meals(self.data)
            ],
            **out,
            "next": "Ask the family what they already have, which they tick on the Groceries page under Extra shopping, and whether they approve the list. Then read it with get_shopping_list and week 'extra'.",
        }

    def _picks(self, recipe: Data, wanted: list[str] | None) -> list[str]:
        """Choices given as 'Meat: Venison', once it's sure the recipe has them."""
        picks = [": ".join(rules.split_choice(pick) or (pick,)) for pick in dict.fromkeys(wanted or [])]
        offered = [f"{group['group']}: {option['name']}" for group in rules.choices(recipe) for option in group["options"]]
        if wrong := [pick for pick in picks if pick not in offered]:
            raise KitchenError(f"{recipe['name']} has no choice “{wrong[0]}”." + (f" It has: {', '.join(offered)}." if offered else " It has no choices."))
        return picks

    # What the store sells

    def research_queue(self, limit: int | None) -> Data:
        """What has to be looked up at the store, the most useful first."""
        today = self.kitchen.today()
        need = {line["ingredient"]: line for line in rules.shopping_list(self.data, self.data["shopping_week"])["buy"]}
        need |= {line["ingredient"]: line for line in rules.shopping_list(self.data, rules.EXTRA)["buy"] if line["ingredient"] not in need}
        used: dict[str, int] = {}
        for recipe in self.data["recipes"].values():
            for key in {line.get("ingredient") for line in recipe["lines"]}:
                used[key or ""] = used.get(key or "", 0) + 1
        rank = {"brands wanted": 0, "new ingredient": 2, "never researched": 3, "no price": 3, "price is old": 4, "not found last time": 5}
        waiting = []
        for item in self.data["ingredients"].values():
            # What no recipe uses is never bought, so nobody needs its price.
            if (why := products.why_research(self.data, item, today)) and (item["id"] in need or used.get(item["id"])):
                order = min(rank[why], 1) if item["id"] in need else rank[why]
                waiting.append(((order, products.researched(item) or "", -used.get(item["id"], 0), item["name"].lower()), why, item))
        waiting.sort(key=lambda row: row[0])
        out = []
        for _, why, item in waiting[: limit or QUEUE]:
            line = need.get(item["id"])
            out.append(
                {
                    "ingredient": item["name"], "why": why, "find": "the name brands there are, with a size and price for each" if why == "brands wanted" else self._what_to_find(item),
                    "brand": None if why == "brands wanted" else products.brand_of(self.data, item), "counted_in": item["unit"], "expected_package": item.get("package"), "aisle": item.get("category"),
                    "on_a_list_now": bool(line), **({"needed": f"{quantity.plain(line['need'])} {line['unit']}"} if line else {}),
                    **({"buy_it_whole": "A block or piece, not shredded, grated or sliced."} if line and line.get("forms") else {}), **({"notes": item["notes"]} if item.get("notes") else {}),
                    "on_file": [{key: size.get(key) for key in ("brand", "product", "size", "price", "at")} for size in item.get("sizes") or [] if not size.get("gone")],
                }
            )  # fmt: skip
        unread = [
            {"ingredient": item["name"], "counted_in": item["unit"], "sizes": [f"{size['product']}, “{size['size']}”" for size in sizes]}
            for item in self.data["ingredients"].values()
            if (item["id"] in need or used.get(item["id"])) and (sizes := products.unread(self.data, item))
        ]
        return {
            "today": today, "still_to_do": len(waiting), "queue": out, **({"sizes_not_understood": unread} if unread else {}), "prices_last_days": products.setting(self.data, "stale_days"), "usual_brand": products.setting(self.data, "brand"),
            "next": "Look each one up on the store's own page and send what it says with record_store_research, ten or so at a time." if out else "Nothing has to be looked up. Every price is recent.",
        }  # fmt: skip

    def _what_to_find(self, item: Data) -> str:
        brand = products.brand_of(self.data, item)
        loose = products.fits_brand(self.data, item, products.NO_BRAND) and not products.same(brand, products.NO_BRAND)
        return f"every size of {brand}" + (", and of what has no brand, such as loose produce" if loose else "")

    @callback
    def record_research(self, store: str, found: list[Data]) -> Data:
        """Put what the store's pages said on file, stamped with today. All of it or none of it."""
        day = self.kitchen.today()
        rows = [(self._find("ingredients", entry["ingredient"]), entry) for entry in found]
        for item, entry in rows:
            if sum(other is item for other, _ in rows) > 1:
                raise KitchenError(f"{item['name']} is in there twice. Put all its products in one entry.")
            if bool(entry.get("products")) == bool(entry.get("not_found")):
                raise KitchenError(f"{item['name']}: give the products that were found, or not_found.")
            for product in entry.get("products") or []:
                for key, text in (("price", "price"), ("sale_price", "sale price")):
                    if product.get(key) is not None:
                        _positive(product[key], f"The {text} of {product['product']}")
                if product.get("sale_price") and not product.get("price"):
                    raise KitchenError(f"{product['product']}: give the regular price too. Totals go by that one.")
        saved, moved, unread, unsaid = [], [], [], []
        for item, entry in rows:
            before = [size["id"] for size in item.get("sizes") or [] if not size.get("gone")]
            given = [
                {**{key: product.get(key) for key in ("brand", "product", "size", "price", "sale_price", "sale_ends", "note")}, "coupon": product["needs_coupon"], "by_weight": product["by_weight"], "available": product["available"], "gone": product["no_longer_sold"]}
                for product in entry.get("products") or []
            ]
            told = products.record(self.data, item, given, day, products.tidy(store), "research")
            saved.append({"ingredient": item["name"], "products": told["saved"]} if given else {"ingredient": item["name"], "products": [], "result": "Noted as not found."})
            moved += [f"{item['name']}: {text}" for text in told["moved"]]
            unread += [f"{item['name']}: {text}" for text in told["unread"]]
            looked = {products.brand_name(product["brand"]).lower() for product in given}
            unsaid += [
                f"{item['name']}: {size['product']} ({size['size']}), last seen {size['at']}"
                for size in item.get("sizes") or []
                if size["id"] in before and size["at"] != day and not size.get("gone") and size["brand"].lower() in looked
            ]
        self.kitchen.changed()
        self.kitchen.tell("prices_recorded", {"things": len(rows), "store": products.tidy(store)})
        return {
            "saved": True, "date": day, "understood": saved, "moved_more_than_15_percent": moved, "size_not_understood": unread, "on_file_but_not_mentioned": unsaid,
            "still_to_do": self.research_queue(1)["still_to_do"],
            "next": " ".join([
                "Compare one_costs and holds with the page.", *(["Look again at the prices that moved a lot, and send a row again if it was misread."] if moved else []),
                *(["Send the ones whose size wasn't understood again, under the same product name, with the net weight or the count printed on the package."] if unread else []),
                *(["For each size on file you didn't mention: send its price, or no_longer_sold if the store dropped it."] if unsaid else []),
            ]),
        }  # fmt: skip

    @callback
    def choose_brand(self, name: str, brand: str | None, look: bool, order: Data, by: str) -> Data:
        """Change the brand of an ingredient, on someone's word."""
        item = self._find("ingredients", name)
        if look == bool(brand):
            raise KitchenError("Give the brand they chose, or find_brands if they want to see which ones there are.")
        self.kitchen.set_brand(item["id"], brand, choose=look)
        now = products.brand_of(self.data, item)
        self._note(by, order, f"{item['name']}: wants to see the name brands" if look else f"{item['name']}: brand is now {now}")
        self.kitchen.changed()
        known = [entry for entry in products.brands(item) if products.same(entry["brand"], now)]
        return {
            "saved": True, "ingredient": item["name"], "brand": now, "brands_on_file": [{"brand": entry["brand"], "sizes": [f"{size['product']}, {size['size']}" + (f", ${size['each']:.2f}" if size["each"] is not None else "") for size in entry["sizes"]]} for entry in products.brands(item)],
            "list": self._list_status(self.data["shopping_week"]),
            "next": "Look up the name brands and send them with record_store_research. Then show the family what you found." if look
            else "The list uses this brand from now on. If it was approved and changed, it has to be approved again." if known
            else f"There are no sizes of {now} on file yet. Look them up and send them with record_store_research.",
        }  # fmt: skip

    # The cart

    @callback
    def report_cart(self, week: str | None, reported: list[Data], by: str) -> Data:
        """Compare what is in the store's cart with the approved list, and show the family."""
        week = week or self.data["shopping_week"]
        if (status := self._list_status(week)) != "approved":
            raise KitchenError(f"The list for {week} is {status}, so there is nothing to compare a cart with. Someone in the family has to approve it first.")
        approval = self.data["approvals"][week]
        for product in reported:
            _positive(product["count"] or 1, f"The count of {product['item']}")
        result = cart.check(approval["list"], reported)
        names = {line["name"].lower(): line["ingredient"] for line in approval["list"]["buy"]}
        for product in reported:
            # What a cart page shows is as good a price as one that was looked up.
            item = self.data["ingredients"].get(names.get(product["item"].strip().lower(), ""))
            if item and product.get("price") and product["count"] and not product["substitute"]:
                _positive(product["price"], f"The price of {product['item']}")
                brand = product.get("brand") or products.brand_of(self.data, item)
                products.record(self.data, item, [{"brand": brand, "product": product["product"], "size": product["size"], "price": product["price"], "sale_price": product.get("sale_price"), "available": True}], self.kitchen.today(), None, "cart")
        # The cart comes to what they'd pay now. What is kept for later weeks is the regular price.
        total = sum((product.get("sale_price") or product.get("price") or 0) * product["count"] for product in reported)
        if total:
            result["total"], result["without_price"] = round(total, 2), sum(1 for product in reported if product["count"] and not product.get("price"))
        self.data["carts"][week] = {"by": by, "at": dt_util.utcnow().isoformat(), "fingerprint": approval["list"]["fingerprint"], **result}
        self.kitchen.changed()
        self.kitchen.tell("cart_reported", {"week": week, "to_fix": sum(line["status"] in (cart.SHORT, cart.MISSING, cart.OVER, cart.SIZE) for line in result["lines"]), "total": result.get("total")})
        fix = [line for line in result["lines"] if line["status"] in (cart.SHORT, cart.MISSING, cart.OVER, cart.SIZE)]
        swaps = [line for line in result["lines"] if line["status"] == cart.SWAP]
        return {
            "saved": True,
            "week": week,
            "matches": sum(line["status"] == cart.OK for line in result["lines"]),
            "of": len(result["lines"]),
            "to_fix": [{"item": line["name"], "asked": line["asked"], "in_cart": line["got"] or "nothing", "problem": line["text"]} for line in fix],
            "substitutes_for_the_family_to_check": [{"item": line["name"], "asked": line["asked"], "in_cart": line["got"]} for line in swaps],
            "not_on_the_list": result["extras"],
            "next": "Fix what you can in the cart, then report the whole cart again. Tell the family what is left. Don't check out: a person does that."
            if fix
            else "The cart covers the list. Tell the family it's ready to look over. Don't check out: a person does that.",
        }
