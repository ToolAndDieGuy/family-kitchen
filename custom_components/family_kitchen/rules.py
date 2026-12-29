"""The kitchen's rules: what a week needs, what to buy, and what must be fixed first.

Plain functions over the stored data. No Home Assistant imports, so every rule
here can be tested on its own.
"""

from __future__ import annotations

from datetime import date, timedelta
import hashlib
import json
import re
from typing import Any

from . import products
from .cart import asked
from .quantity import check_wording, names as names_item, overlap, plain, unlisted, volume_ratios

type Data = dict[str, Any]

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
LONG_DAYS = {"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday", "Fri": "Friday", "Sat": "Saturday", "Sun": "Sunday"}
EFFORTS = ("Low", "Medium", "High")
CONFIRMED = "Confirmed"
CARRY = "Carry over"
LEFTOVERS = "Leftovers"
SLOTS = (CONFIRMED, *EFFORTS, LEFTOVERS, CARRY)
# Favorites are the family's own picks. Bulk came in from cookbooks, photos and screenshots. The rest were suggested.
TIERS = ("Favorites", "To try", "Bulk")
# The name of the list for shopping outside the weekly plan, where the others are named by their Monday.
EXTRA = "extra"
MEALS = ("Dinner", "Breakfast", "Lunch", "Snack", "Drink")
RATINGS = ("Make again", "Fine", "Skip it")
WHOLE = "Whole recipe"
SCALE = "Scale to us"
# What this family eats at one dinner.
OUR_SERVINGS = 2.5
UNITS = ("count", "oz", "lb", "cup", "tbsp", "tsp", "clove", "stalk", "scoop")
CATEGORIES = (
    "Produce", "Meat", "Dairy & eggs", "Bakery", "Pasta & grains",
    "Jars & cans", "Sauces & oils", "Spices & baking", "Frozen", "Drinks",
)  # fmt: skip


def monday(day: date) -> str:
    """The Monday of that day's week, which names the week."""
    return (day - timedelta(days=day.weekday())).isoformat()


def next_week(week: str) -> str:
    """The Monday after this one."""
    return (date.fromisoformat(week) + timedelta(days=7)).isoformat()


def servings_to_make(meal: Data, recipe: Data | None, ours: float = OUR_SERVINGS) -> float | None:
    """How many servings to cook. None when it can't be known. `ours` is what the family eats at one dinner."""
    if meal.get("servings"):
        return float(meal["servings"])
    if not recipe or not recipe.get("servings"):
        return None
    if recipe.get("batch") == SCALE:
        return ours
    return max(float(recipe["servings"]), ours)


def split_choice(choice: str | None) -> tuple[str, str] | None:
    """“Meat: Venison” is the group Meat and the option Venison."""
    group, colon, option = (choice or "").partition(":")
    return (group.strip(), option.strip()) if colon and group.strip() and option.strip() else None


def choices(recipe: Data | None, picks: list[str] | None = None) -> list[Data]:
    """The either/or ingredients of a recipe, and how much of each version to buy.

    Every version has its own lines, with the full amount. Nothing picked buys the
    usual one. Picking two shares the amount between them. A share of None everywhere
    in a group means nobody has said what to buy.
    """
    groups: dict[str, dict[str, bool]] = {}
    for line in (recipe or {}).get("lines", []):
        if found := split_choice(line.get("choice")):
            options = groups.setdefault(found[0], {})
            options[found[1]] = options.get(found[1], False) or bool(line.get("usual"))
    out = []
    for group, options in groups.items():
        chosen = [option for option in options if f"{group}: {option}" in (picks or [])]
        usual = next((option for option, is_usual in options.items() if is_usual), None)
        buying = chosen or ([usual] if usual else [])
        out.append(
            {
                "group": group,
                "picked": bool(chosen),
                "options": [
                    {"name": option, "usual": option == usual, "share": (1 / len(buying) if option in buying else 0) if buying else None}
                    for option in options
                ],
            }
        )
    return out


def tidy_choices(recipe: Data) -> None:
    """Keep the either/or lines sensible: at least two versions, and only one usual one."""
    for group in choices(recipe):
        only = len(group["options"]) == 1
        usual = next((option["name"] for option in group["options"] if option["usual"]), None)
        for line in recipe["lines"]:
            if (found := split_choice(line.get("choice"))) and found[0] == group["group"]:
                if only:
                    line.pop("choice", None)
                    line.pop("usual", None)
                else:
                    line["choice"], line["usual"] = ": ".join(found), found[1] == usual


def is_shopped(meal: Data) -> bool:
    """Whether this dinner's ingredients belong on the week's list."""
    return meal["slot"] in (CONFIRMED, CARRY) and meal["type"] != LEFTOVERS and not meal.get("already_bought")


def extra_meals(data: Data) -> list[Data]:
    """The recipes being shopped for outside the plan, in the shape of dinners."""
    return [
        {
            "id": entry["id"], "week": EXTRA, "day": "", "slot": CONFIRMED, "type": "Cook", "recipe": entry["recipe"],
            "title": data["recipes"].get(entry["recipe"], {}).get("name", "A recipe that's gone"), "servings": entry.get("servings"), "picks": entry.get("picks"),
        }
        for entry in data["extra"]["recipes"]
    ]  # fmt: skip


def in_the_house(data: Data, week: str, item: Data) -> tuple[bool, float | None]:
    """Whether something needs no buying, and how much of it there is. The extra list keeps its own answers."""
    if week != EXTRA:
        return bool(item.get("have_it")), item.get("on_hand")
    said = data["extra"]["house"].get(item["id"], {})
    return said.get("have_it", bool(item.get("staple")) and not item.get("first_time")), said.get("on_hand")


# "Parmesan, grated" and "Parmesan, shredded" are one cheese in two forms. "Fresh mozzarella" or
# "Cream cheese, light" are another thing altogether, so only these words count.
_FORM = re.compile(r"^(?P<what>[^,]+), (?:freshly |finely |thinly |coarsely )?(?P<form>grated|shredded|shaved|sliced|crumbled|cubed|block|wedge)$", re.IGNORECASE)
_WHOLE = ("block", "wedge")
OUNCES = {"oz": 1.0, "lb": 16.0}


def form_of(item: Data) -> tuple[str, str] | None:
    """The cheese and its form, such as ("parmesan", "grated"), for one that a block could stand in for."""
    if item.get("category") != "Dairy & eggs" or not (found := _FORM.match(item.get("name") or "")) or _ounces(item) is None:
        return None
    return found["what"].strip().lower(), found["form"].lower()


def _ounces(item: Data) -> float | None:
    """What one unit of it weighs. Slices are worked out from their package: 8 oz pack (about 12 slices)."""
    if item.get("unit") in OUNCES:
        return OUNCES[item["unit"]]
    if item.get("unit") == "count" and item.get("package_size") and (found := re.search(r"([\d.]+)\s*oz\b", item.get("package") or "")):
        return float(found[1]) / item["package_size"]
    return None


def missing_blocks(data: Data) -> list[str]:
    """Cheeses known in several forms, but not yet as a block."""
    forms: dict[str, set[str]] = {}
    names: dict[str, str] = {}
    for item in data["ingredients"].values():
        if found := form_of(item):
            forms.setdefault(found[0], set()).add(found[1])
            names.setdefault(found[0], item["name"].split(",")[0].strip())
    return [names[what] for what, known in forms.items() if len(known) > 1 and not known & {*_WHOLE}]


def _buy_blocks(data: Data, week: str, needs: dict[str, list[Data]]) -> dict[str, list[Data]]:
    """Where the dinners need one cheese in several forms, turn them into one block. Says which forms went into it.

    A form that's in the house already, or covered by what's on hand, is left alone.
    """
    ingredients = data["ingredients"]
    blocks = {found[0]: item for item in ingredients.values() if (found := form_of(item)) and found[1] in _WHOLE}
    groups: dict[str, list[str]] = {}
    for item_id, uses in needs.items():
        if not (found := form_of(ingredients[item_id])) or found[0] not in blocks:
            continue
        have_it, on_hand = in_the_house(data, week, ingredients[item_id])
        if found[1] not in _WHOLE and (have_it or (on_hand or 0) >= sum(use["qty"] for use in uses) - 1e-9):
            continue
        groups.setdefault(found[0], []).append(item_id)
    made: dict[str, list[Data]] = {}
    for what, members in groups.items():
        if len(members) < 2:
            continue
        block = blocks[what]
        made[block["id"]] = []
        uses = []
        for item_id in members:
            item, own = ingredients[item_id], needs.pop(item_id)
            by = (_ounces(item) or 0) / (_ounces(block) or 1)
            uses += [{**use, "qty": use["qty"] * by} for use in own]
            made[block["id"]].append({
                "ingredient": item_id, "form": (form_of(item) or ("", ""))[1], "need": round(sum(use["qty"] for use in own) * by, 2),
                "on_hand": 0 if item is block else (in_the_house(data, week, item)[1] or 0) * by,
            })  # fmt: skip
        needs[block["id"]] = uses
    return made


def shopping_list(data: Data, week: str) -> Data:
    """Work out a week's list, or the extra one, line by line, with everything that is wrong with it."""
    recipes, ingredients = data["recipes"], data["ingredients"]
    needs: dict[str, list[Data]] = {}
    problems: list[Data] = []
    counted: list[Data] = []

    ours = products.setting(data, "servings")
    approval = data["approvals"].get(week)
    frozen = {line["ingredient"]: line for line in approval["list"]["buy"]} if approval else {}

    meals = extra_meals(data) if week == EXTRA else sorted((m for m in data["meals"].values() if m["week"] == week), key=meal_order)
    for meal in meals:
        if not is_shopped(meal):
            continue
        where = {"meal": meal["id"], "day": meal["day"], "title": meal["title"]}
        recipe = recipes.get(meal.get("recipe") or "")
        if recipe is None:
            problems.append({**where, "kind": "no_recipe", "text": "No recipe is linked, so nothing can be bought for it."})
            continue
        where["recipe"] = recipe["id"]
        if not recipe.get("servings"):
            problems.append({**where, "kind": "no_servings", "text": "The recipe doesn't say how many it serves."})
            continue
        if not recipe.get("lines"):
            problems.append({**where, "kind": "no_lines", "text": "The recipe has no ingredients listed."})
            continue
        make = servings_to_make(meal, recipe, ours) or 0
        batches = make / recipe["servings"]
        counted.append({**where, "servings": make, "batches": round(batches, 4)})
        shares: dict[str, float] = {}
        for group in choices(recipe, meal.get("picks")):
            for option in group["options"]:
                shares[f"{group['group']}: {option['name']}"] = option["share"] or 0
            if group["options"][0]["share"] is None:
                names = " or ".join(option["name"] for option in group["options"])
                problems.append({**where, "kind": "no_choice", "text": f"Choose what to buy for {group['group'].lower()}: {names}."})
        for line in recipe["lines"]:
            choice = split_choice(line.get("choice"))
            share = shares[": ".join(choice)] if choice else 1
            if not share:
                continue
            item = ingredients.get(line.get("ingredient") or "")
            wording = line.get("as_written") or "An ingredient"
            if item is None:
                problems.append({**where, "kind": "no_ingredient", "text": f"“{wording}” isn't matched to anything on the shopping side."})
            elif line.get("qty") is None:
                # A blank amount of something always kept in the house is "to taste".
                if not (item.get("staple") and in_the_house(data, week, item)[0]):
                    problems.append({**where, "kind": "no_amount", "text": f"{item['name']} has no amount (“{wording}”)."})
            else:
                needs.setdefault(item["id"], []).append(
                    {"title": meal["title"], "day": meal["day"], "qty": line["qty"] * batches * share, "as_written": line.get("as_written"), "share": share}
                )

    blocks = _buy_blocks(data, week, needs)
    lines = []
    for item_id, uses in needs.items():
        item = ingredients[item_id]
        forms = blocks.get(item_id, [])
        need = round(sum(use["qty"] for use in uses), 2)
        have_it, on_hand = in_the_house(data, week, item)
        own, more = on_hand, sum(form["on_hand"] for form in forms)
        if more:
            on_hand = round((on_hand or 0) + more, 2)
        bought = _as_approved(data, item, frozen.get(item_id), approval, need, on_hand) if item.get("unit") else None
        if bought is None and item.get("unit"):
            bought = products.buy(data, item, need, on_hand)
        if bought is None:
            problems.append({"kind": "no_size", "ingredient": item_id, "title": item["name"], "text": "The package size is missing, so packages can't be counted."})
            continue
        line = {
            **({"forms": [{"form": form["form"], "need": form["need"]} for form in forms], "own_on_hand": own} if forms else {}),
            "ingredient": item_id,
            "name": item["name"],
            "category": item.get("category"),
            "unit": item["unit"],
            "need": need,
            "on_hand": on_hand,
            "have_it": have_it,
            "staple": bool(item.get("staple")),
            **bought,
            "uses": [{**use, "qty": round(use["qty"], 2)} for use in uses],
        }
        line["cost"], line["priced_at"] = products.cost_of(data, item, line)
        lines.append(line)
    order = {name: index for index, name in enumerate(CATEGORIES)}
    lines.sort(key=lambda line: (order.get(line["category"], 99), line["name"].lower()))

    result = {
        "week": week,
        "buy": [line for line in lines if line["packages"] and not line["have_it"]],
        "have": [line for line in lines if not line["packages"] or line["have_it"]],
        "meals": counted,
        "problems": problems,
    }
    result["fingerprint"] = fingerprint(result)
    return result


APPROVED = ("package", "package_size", "size_checked", "packages", "left", "brand", "why", "products")


def _as_approved(data: Data, item: Data, line: Data | None, approval: Data | None, need: float, on_hand: float | None) -> Data | None:
    """The packages someone approved, while the dinners still need the same.

    New sizes and prices from the store mustn't undo an approval. A size or brand that a
    person changes afterwards does.
    """
    if line is None or approval is None or abs(line["need"] - need) > 0.005 or (line["on_hand"] or 0) != (on_hand or 0):
        return None
    if max(item.get("edited_at") or "", (data.get("settings") or {}).get("edited_at") or "") > approval["at"]:
        return None
    return {key: line[key] for key in APPROVED if key in line}


def said_forms(line: Data, amounts: bool = True) -> str:
    """What a block is for, such as "3 oz grated and 6 oz shredded"."""
    said = [f"{form['need']:g} {line['unit']} {form['form']}" if amounts else form["form"] for form in line["forms"] if form["form"] not in _WHOLE]
    return (" and " if amounts else " or ").join([", ".join(said[:-1]), said[-1]] if len(said) > 1 else said)


def fingerprint(result: Data) -> str:
    """A short code for exactly what would be bought, so an approval can't cover anything else."""
    what = [(line["ingredient"], line["packages"], line["package_size"], asked(line) if line.get("products") else line["package"]) for line in result["buy"]]
    return hashlib.sha256(json.dumps(sorted(what)).encode()).hexdigest()[:12]


def changes(approved: Data, current: Data) -> list[str]:
    """What is different between the approved list and the list as it stands."""
    old = {line["ingredient"]: line for line in approved["buy"]}
    new = {line["ingredient"]: line for line in current["buy"]}
    out = [f"{new[key]['name']} was added ({new[key]['packages']})" for key in new.keys() - old.keys()]
    out += [f"{old[key]['name']} is no longer needed" for key in old.keys() - new.keys()]
    for key in new.keys() & old.keys():
        if (new[key].get("products") or old[key].get("products")) and asked(new[key]) != asked(old[key]):
            out.append(f"{new[key]['name']}: {asked(old[key])} approved, now {asked(new[key])}")
        elif new[key]["packages"] != old[key]["packages"]:
            out.append(f"{new[key]['name']}: {old[key]['packages']} approved, now {new[key]['packages']}")
        elif new[key]["package"] != old[key]["package"] or new[key]["package_size"] != old[key]["package_size"]:
            out.append(f"{new[key]['name']}: package size changed")
    return sorted(out)


def meal_order(meal: Data) -> tuple[int, int, str]:
    """Sort by day, then slot, then name."""
    day = DAYS.index(meal["day"]) if meal["day"] in DAYS else 7
    slot = SLOTS.index(meal["slot"]) if meal["slot"] in SLOTS else 9
    return day, slot, meal["title"]


def amount_warnings(data: Data) -> dict[str, list[Data]]:
    """Recipe amounts worth a second look, by recipe: {recipe id: [{line, text}]}."""
    out: dict[str, list[Data]] = {}
    rows = []
    for recipe in data["recipes"].values():
        for index, line in enumerate(recipe.get("lines", [])):
            item = data["ingredients"].get(line.get("ingredient") or "")
            if item is None or line.get("qty") is None or line.get("checked"):
                continue
            if line.get("ask"):
                out.setdefault(recipe["id"], []).append({"line": index, "text": line["ask"]})
                continue
            reads = check_wording(line.get("as_written"), line["qty"], item.get("unit"))
            if reads:
                text = f"{item['name']}: shopping uses {plain(line['qty'])} {item['unit']}, but “{line['as_written']}” reads as {reads}."
                out.setdefault(recipe["id"], []).append({"line": index, "text": text})
            else:
                rows.append((f"{recipe['id']}/{index}", line["qty"], line.get("as_written") or "", item["id"]))
    for key, (qty, usual) in volume_ratios(rows).items():
        recipe_id, index = key.split("/")
        line = data["recipes"][recipe_id]["lines"][int(index)]
        item = data["ingredients"][line["ingredient"]]
        text = f"{item['name']}: “{line['as_written']}” is stored as {plain(qty)} {item['unit']}. Other recipes would make it about {plain(usual)}."
        out.setdefault(recipe_id, []).append({"line": int(index), "text": text})
    return out


def missing_lines(data: Data, recipe: Data) -> list[str]:
    """Ingredients in the recipe's own list that nothing on the shopping side covers."""
    names = data["ingredients"]
    lines = [f"{line.get('as_written') or ''} {names.get(line.get('ingredient') or '', {}).get('name', '')}" for line in recipe.get("lines", [])]
    ignored = set(recipe.get("ignored") or [])
    return [text for text in unlisted(recipe.get("written") or [], lines) if text not in ignored]


def rows(data: Data, recipe: Data) -> Data:
    """The recipe's ingredient list with what is bought for each line of it.

    {rows: [{text, heading, lines}], loose: [lines that belong to none]}. The recipe's words and
    the shopping lines are kept apart, so this works out which belong together: the same wording
    first, then the ingredient's name in the wording, then the most words in common.
    """
    written = recipe.get("written") or []
    lines = recipe.get("lines") or []
    out = [{"text": text, "heading": text.startswith("# "), "lines": []} for text in written]
    left = set(range(len(lines)))
    name = [data["ingredients"].get(line.get("ingredient") or "", {}).get("name") or "" for line in lines]

    def put(at: int, line: int) -> None:
        out[at]["lines"].append(line)
        left.discard(line)

    for line in range(len(lines)):
        for at, row in enumerate(out):
            if not row["heading"] and row["text"] == lines[line].get("as_written"):
                put(at, line)
                break
    for line in sorted(left):
        fits = [at for at, row in enumerate(out) if not row["heading"] and name[line] and names_item(name[line], row["text"])]
        if fits:
            # “2 tbsp butter” and “butter for the pan” can share one line. Two lines for butter take one each.
            best = max(fits, key=lambda at: (overlap(lines[line].get("as_written") or "", out[at]["text"]), -len(out[at]["lines"]), -at))
            own = [at for at in fits if not out[at]["lines"]]
            for at in own if len([other for other in left if name[other] == name[line]]) <= 1 else [best]:
                put(at, line)
            if line in left:
                put(best, line)
    for line in sorted(left):
        words = f"{lines[line].get('as_written') or ''} {name[line]}"
        # A line that already has its ingredient isn't a guess's to take: powdered sugar stays off “1½ cups sugar”.
        scored = [(overlap(words, row["text"]), -at) for at, row in enumerate(out) if not row["heading"] and not row["lines"]]
        if scored and max(scored)[0] >= 0.2:
            put(-max(scored)[1], line)
    # The other versions of a choice go where the usual one is.
    groups = {found[0]: at for at, row in enumerate(out) for line in row["lines"] if (found := split_choice(lines[line].get("choice")))}
    for line in sorted(left):
        if (found := split_choice(lines[line].get("choice"))) and found[0] in groups:
            put(groups[found[0]], line)
    return {"rows": out, "loose": sorted(left)}


def date_of(meal: Data) -> str:
    """The date a dinner is planned for."""
    return (date.fromisoformat(meal["week"]) + timedelta(days=DAYS.index(meal["day"]))).isoformat()


def dinners_on(data: Data, day: str) -> list[Data]:
    """The picked dinners for a date, in the order they're shown."""
    return [
        meal
        for meal in sorted(data["meals"].values(), key=meal_order)
        if meal["slot"] == CONFIRMED and not meal.get("moved_to") and meal["day"] in DAYS and date_of(meal) == day
    ]


def name_of(data: Data, meal: Data) -> str:
    """What a dinner is called: the recipe's own name, since the plan's title can carry planning notes."""
    recipe = data["recipes"].get(meal.get("recipe") or "")
    return recipe["name"] if recipe else meal["title"]


def dinners_by_day(data: Data, first_week: str) -> dict[str, Data]:
    """What is for dinner on each date from this week on: {date: {title, servings, about}}.

    A dinner that is moving to next week isn't eaten on its old day, so it's left out.
    Several dishes on one day become one entry.
    """
    out: dict[str, Data] = {}
    for meal in sorted(data["meals"].values(), key=meal_order):
        if meal["slot"] != CONFIRMED or meal["week"] < first_week or meal.get("moved_to") or meal["day"] not in DAYS:
            continue
        day = date_of(meal)
        recipe = data["recipes"].get(meal.get("recipe") or "")
        title = name_of(data, meal)
        makes = servings_to_make(meal, recipe, products.setting(data, "servings")) if recipe else None
        about = recipe.get("total_time") if recipe else None
        if day in out:
            out[day]["title"] += f" + {title}"
            out[day]["servings"] = None
            out[day]["about"] = ""
        else:
            out[day] = {"title": title, "servings": int(makes) if makes and makes == int(makes) else None, "about": about or ""}
    return out


def history(data: Data) -> dict[str, Data]:
    """Times cooked and ratings, by recipe."""
    out: dict[str, Data] = {}
    for meal in data["meals"].values():
        if not meal.get("recipe") or not (meal.get("cooked") or meal.get("rating")):
            continue
        entry = out.setdefault(meal["recipe"], {"cooked": 0, "last": None, "ratings": {}})
        if meal.get("cooked"):
            entry["cooked"] += 1
            entry["last"] = max(entry["last"] or "", meal["week"])
        if meal.get("rating"):
            entry["ratings"][meal["rating"]] = entry["ratings"].get(meal["rating"], 0) + 1
    return out


def confirm(data: Data, meal_id: str) -> None:
    """Pick this option for its day. Another picked option goes back to its place.

    Dishes added on purpose from the recipe list (side dishes, a second dinner)
    are left alone.
    """
    meal = data["meals"][meal_id]
    for other in list(data["meals"].values()):
        if other["week"] == meal["week"] and other["day"] == meal["day"] and other["slot"] == CONFIRMED and not other.get("added") and other is not meal:
            put_back(data, other)
    meal["slot"] = CONFIRMED


def place(data: Data, meal_id: str, day: str) -> list[Data]:
    """Put a dinner on a day, and say which dinners had to make room.

    An idea becomes that day's dinner, and what was picked there goes back to
    the ideas. A dinner that was picked already trades places with the other day.
    """
    meal = data["meals"][meal_id]
    there = [other for other in data["meals"].values() if other["week"] == meal["week"] and other["day"] == day and other is not meal and other["slot"] in (CONFIRMED, CARRY) and not other.get("moved_to")]
    if meal["slot"] in (CONFIRMED, CARRY):
        if meal["day"] == day:
            return []
        for other in there:
            other["day"] = meal["day"]
        meal["day"] = day
        return there
    meal["day"] = day
    confirm(data, meal_id)
    return [other for other in there if other["slot"] not in (CONFIRMED, CARRY) or other["id"] not in data["meals"]]


def put_back(data: Data, meal: Data) -> None:
    """Return a picked dinner to the options."""
    if meal["type"] == LEFTOVERS:
        del data["meals"][meal["id"]]
        return
    recipe = data["recipes"].get(meal.get("recipe") or "", {})
    meal["slot"] = meal.get("option") or recipe.get("effort") or "Medium"


def start_week(data: Data, week: str, new_id: Any) -> list[str]:
    """Begin a week: bring over what was bought but not cooked, and reset the pantry ticks."""
    old = data["shopping_week"]
    if week <= old:
        raise ValueError("That week has already started.")
    moved = []
    for meal in [m for m in data["meals"].values() if m["week"] == old and m["slot"] == CARRY and not m.get("cooked")]:
        key = new_id()
        data["meals"][key] = {
            **meal, "id": key, "week": week, "slot": CONFIRMED, "already_bought": True, "carried": True, "added": True, "rating": None,
        }  # fmt: skip
        # The old row stays as a record, but must never be moved a second time.
        meal["moved_to"] = week
        moved.append(meal["title"])
    bought = {line["ingredient"] for line in (data["approvals"].get(old) or {"list": {"buy": []}})["list"]["buy"]}
    for item in data["ingredients"].values():
        # A new staple isn't in the house until it has been bought once.
        if item["id"] in bought:
            item.pop("first_time", None)
        item["have_it"] = bool(item.get("staple")) and not item.get("first_time")
        # Last week's amount was there to be cooked. Keeping it would buy too little.
        item["had"] = item.get("on_hand")
        item["on_hand"] = None
    data["shopping_week"] = week
    return moved


# What it costs


def recipe_cost(data: Data, recipe: Data | None, batches: float = 1, picks: list[str] | None = None) -> Data | None:
    """What the food in a recipe costs, by the amounts it uses rather than the packages: {total, unpriced, known}.

    Known means nearly everything has a price, so the total can stand on its own. Something always kept in the house only counts once its price is known. None without any price.
    """
    if not recipe or not recipe.get("lines"):
        return None
    shares = {f"{group['group']}: {option['name']}": option["share"] or 0 for group in choices(recipe, picks) for option in group["options"]}
    total, priced, unpriced = 0.0, 0, []
    for line in recipe["lines"]:
        item = data["ingredients"].get(line.get("ingredient") or "")
        share = shares.get(": ".join(split_choice(line.get("choice")) or ()), 1) if line.get("choice") else 1
        if item is None or not share or line.get("qty") is None:
            continue
        qty = line["qty"] * batches * share
        if (each := products.unit_price(data, item, qty)) is not None:
            total += each * qty
            priced += 1
        elif not item.get("staple"):
            unpriced.append(item["name"])
    return {"total": round(total, 2), "unpriced": sorted(set(unpriced)), "known": len(unpriced) * 4 <= priced} if priced else None


def batches_of(data: Data, meal: Data) -> float | None:
    """How many times the recipe is made for this dinner."""
    recipe = data["recipes"].get(meal.get("recipe") or "")
    make = servings_to_make(meal, recipe, products.setting(data, "servings"))
    return round(make / recipe["servings"], 4) if recipe and recipe.get("servings") and make else None


# Halving a small recipe leaves too little for a dinner.
WORTH_HALVING = 5


def batch_choices(recipe: Data, ours: float) -> list[Data]:
    """How much of a recipe there is to choose from, least first: [{name, servings, makes}]. No servings means its usual amount."""
    serves = recipe["servings"]
    usual = servings_to_make({"servings": None}, recipe, ours)
    out = [{"name": "Whole" if usual == serves else "Enough for us", "servings": None, "makes": usual}, {"name": "Double", "servings": max(serves, ours) * 2, "makes": max(serves, ours) * 2}]
    if serves >= WORTH_HALVING:
        out.append({"name": "Half", "servings": serves / 2, "makes": serves / 2})
    if usual != serves and serves >= ours:
        out.append({"name": "Whole", "servings": serves, "makes": serves})
    return sorted(out, key=lambda choice: choice["makes"])


def list_total(data: Data, week: str) -> float:
    """What the week's list comes to, as far as prices are known."""
    return round(sum(line["cost"] or 0 for line in shopping_list(data, week)["buy"]), 2)


def with_changes(data: Data, change: Any) -> Data:
    """A copy of the dinners to try something out on. Recipes and ingredients are shared and must be left alone."""
    trial = {**data, "meals": {key: dict(meal) for key, meal in data["meals"].items()}}
    change(trial)
    return trial


def thaw(data: Data, meal: Data) -> list[Data]:
    """The meat for a dinner that comes out of the freezer: what is always kept in the house, or was marked as there."""
    recipe = data["recipes"].get(meal.get("recipe") or "")
    batches = batches_of(data, meal)
    if not recipe or not batches:
        return []
    shares = {f"{group['group']}: {option['name']}": option["share"] or 0 for group in choices(recipe, meal.get("picks")) for option in group["options"]}
    out: dict[str, Data] = {}
    for line in recipe["lines"]:
        item = data["ingredients"].get(line.get("ingredient") or "")
        share = shares.get(": ".join(split_choice(line.get("choice")) or ()), 1) if line.get("choice") else 1
        if item is None or not share or item.get("category") != "Meat" or not (item.get("staple") or item.get("have_it")):
            continue
        entry = out.setdefault(item["id"], {"name": item["name"], "amount": 0.0, "unit": item["unit"]})
        entry["amount"] = round(entry["amount"] + (line.get("qty") or 0) * batches * share, 2)
    return list(out.values())
