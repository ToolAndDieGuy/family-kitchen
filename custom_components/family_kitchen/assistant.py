"""What an AI app may do with the kitchen, and what it is told.

It can read, add and correct recipes, suggest dinners and report a store cart.
There is no way from here to pick a dinner, approve a list, delete a recipe,
make one a Favorite, tick off the pantry or mark a change as checked. Those are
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

from . import cart, quantity, rules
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
            "servings_we_eat": rules.OUR_SERVINGS,
            "days": days,
            "nights_without_a_dinner": [day["day"] for day in days if not day["picked"]],
            "left_over_from_picked_dinners": [
                {"ingredient": line["name"], "amount": line["left"], "unit": line["unit"], "keeps": self.data["ingredients"][line["ingredient"]].get("keeps")}
                for line in current["buy"]
                if line["left"] > 0 and not line["staple"]
            ],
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
        if found := self._choices_of(recipe, meal.get("picks")):
            out["choices"] = found
        if meal.get("why"):
            out["why"] = meal["why"]
        return out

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
            {"item": item["name"], "unit": item["unit"], "package": item.get("package"), "package_holds": item.get("package_size"), "always_in_the_house": bool(item.get("staple")), "aisle": item.get("category")}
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
                        "dinners_need": f"{quantity.plain(line['need'])} {line['unit']}", "have": line["on_hand"],
                        "package_size_is_a_guess": not line["size_checked"], "for": sorted({use["title"] for use in line["uses"]}),
                    }
                    for line in approval["list"]["buy"]
                ],
                "next": "Fill the store cart from this list, then call report_cart with what the store's page shows for every item. Never check out.",
            }  # fmt: skip
            return out
        out["next"] = "Don't shop yet. Someone in the family has to approve the list on the Groceries page in Home Assistant."
        if status != "not approved":
            out["changes"] = rules.changes(self.data["approvals"][week]["list"], current)
        out["fix_first"] = [f"{problem['title']}: {problem['text']}" for problem in current["problems"]]
        out["draft_to_talk_about_only"] = [f"{line['name']}: {line['packages']} × {line['package']}" for line in current["buy"]]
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

    @staticmethod
    def _details(given: Data) -> Data:
        """The plain facts of a recipe, tidied."""
        out = {key: given[key] for key in DETAILS if key in given}
        if out.get("servings") is not None:
            out["servings"] = _positive(out["servings"], "Servings")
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
        return {"saved": True, "week": week, "days": {day: [option["recipe"]["name"] for option in here] for day, here in by_day.items()}, "recipes_to_fix": fix, "next": f"{where} The family picks; suggestions aren't on the shopping list until then."}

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
                {"recipe": meal["title"], "servings": rules.servings_to_make(meal, self.data["recipes"][meal["recipe"]]), "to_fix": self._to_fix(self.data["recipes"][meal["recipe"]])}
                for meal in rules.extra_meals(self.data)
            ],
            **out,
            "next": "Ask the family to tick what they already have and approve the list, on the Groceries page under Extra shopping. Then read it with get_shopping_list and week 'extra'.",
        }

    def _picks(self, recipe: Data, wanted: list[str] | None) -> list[str]:
        """Choices given as 'Meat: Venison', once it's sure the recipe has them."""
        picks = [": ".join(rules.split_choice(pick) or (pick,)) for pick in dict.fromkeys(wanted or [])]
        offered = [f"{group['group']}: {option['name']}" for group in rules.choices(recipe) for option in group["options"]]
        if wrong := [pick for pick in picks if pick not in offered]:
            raise KitchenError(f"{recipe['name']} has no choice “{wrong[0]}”." + (f" It has: {', '.join(offered)}." if offered else " It has no choices."))
        return picks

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
        self.data["carts"][week] = {"by": by, "at": dt_util.utcnow().isoformat(), "fingerprint": approval["list"]["fingerprint"], **result}
        self.kitchen.changed()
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
