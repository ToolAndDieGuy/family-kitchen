"""The kitchen's rules: what a week needs, what to buy, and what must be fixed first.

Plain functions over the stored data. No Home Assistant imports, so every rule
here can be tested on its own.
"""

from __future__ import annotations

from datetime import date, timedelta
import hashlib
import json
import math
from typing import Any

from .quantity import check_wording, names as names_item, overlap, plain, unlisted, volume_ratios

type Data = dict[str, Any]

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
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


def servings_to_make(meal: Data, recipe: Data | None) -> float | None:
    """How many servings to cook. None when it can't be known."""
    if meal.get("servings"):
        return float(meal["servings"])
    if not recipe or not recipe.get("servings"):
        return None
    if recipe.get("batch") == SCALE:
        return OUR_SERVINGS
    return max(float(recipe["servings"]), OUR_SERVINGS)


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


def shopping_list(data: Data, week: str) -> Data:
    """Work out a week's list, or the extra one, line by line, with everything that is wrong with it."""
    recipes, ingredients = data["recipes"], data["ingredients"]
    needs: dict[str, list[Data]] = {}
    problems: list[Data] = []
    counted: list[Data] = []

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
        make = servings_to_make(meal, recipe) or 0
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

    lines = []
    for item_id, uses in needs.items():
        item = ingredients[item_id]
        need = round(sum(use["qty"] for use in uses), 2)
        size = item.get("package_size")
        if not item.get("unit") or not size or size <= 0:
            problems.append({"kind": "no_size", "ingredient": item_id, "title": item["name"], "text": "The package size is missing, so packages can't be counted."})
            continue
        have_it, on_hand = in_the_house(data, week, item)
        packages, left = packages_for(need, on_hand, size)
        lines.append(
            {
                "ingredient": item_id,
                "name": item["name"],
                "category": item.get("category"),
                "unit": item["unit"],
                "need": need,
                "on_hand": on_hand,
                "have_it": have_it,
                "staple": bool(item.get("staple")),
                "package": item.get("package"),
                "package_size": size,
                "size_checked": bool(item.get("size_checked")),
                "packages": packages,
                "left": left,
                "uses": [{**use, "qty": round(use["qty"], 2)} for use in uses],
            }
        )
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


def packages_for(need: float, on_hand: float | None, size: float) -> tuple[int, float]:
    """Packages to buy, and how much is left over afterwards."""
    have = on_hand or 0
    # The tiny allowance keeps 3 × 0.1 from becoming one package too many.
    packages = math.ceil(max(0.0, need - have) / size - 1e-9)
    return packages, round(have + packages * size - need, 2)


def fingerprint(result: Data) -> str:
    """A short code for exactly what would be bought, so an approval can't cover anything else."""
    what = [(line["ingredient"], line["packages"], line["package_size"], line["package"]) for line in result["buy"]]
    return hashlib.sha256(json.dumps(sorted(what)).encode()).hexdigest()[:12]


def changes(approved: Data, current: Data) -> list[str]:
    """What is different between the approved list and the list as it stands."""
    old = {line["ingredient"]: line for line in approved["buy"]}
    new = {line["ingredient"]: line for line in current["buy"]}
    out = [f"{new[key]['name']} was added ({new[key]['packages']})" for key in new.keys() - old.keys()]
    out += [f"{old[key]['name']} is no longer needed" for key in old.keys() - new.keys()]
    for key in new.keys() & old.keys():
        if new[key]["packages"] != old[key]["packages"]:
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


def dinners_by_day(data: Data, first_week: str) -> dict[str, Data]:
    """What is for dinner on each date from this week on: {date: {title, servings, about}}.

    A dinner that is moving to next week isn't eaten on its old day, so it's left out.
    Several dishes on one day become one entry.
    """
    out: dict[str, Data] = {}
    for meal in sorted(data["meals"].values(), key=meal_order):
        if meal["slot"] != CONFIRMED or meal["week"] < first_week or meal.get("moved_to") or meal["day"] not in DAYS:
            continue
        day = (date.fromisoformat(meal["week"]) + timedelta(days=DAYS.index(meal["day"]))).isoformat()
        recipe = data["recipes"].get(meal.get("recipe") or "")
        # The recipe's own name: the plan's title can carry planning notes such as "(new, To try)".
        title = recipe["name"] if recipe else meal["title"]
        makes = servings_to_make(meal, recipe) if recipe else None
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
