"""A small made-up kitchen. Nobody's real recipes, so it can be shared and run anywhere.

Dates are worked out from today, so “tonight” and “tomorrow” always have a dinner.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# id: name, aisle, unit, package, holds, extras
ITEMS: dict[str, tuple[Any, ...]] = {
    "chicken": ("Chicken thighs", "Meat", "lb", "about 2 lb pack", 2, {}),
    "venison": ("Ground venison", "Meat", "lb", "1 lb pack", 1, {"staple": True, "have_it": True}),
    "beef": ("Ground beef", "Meat", "lb", "1 lb", 1, {}),
    "cheddar": ("Cheddar, shredded", "Dairy & eggs", "oz", "8 oz bag", 8, {}),
    "parmesan": ("Parmesan, grated", "Dairy & eggs", "oz", "8 oz tub", 8, {}),
    "cream": ("Heavy cream", "Dairy & eggs", "cup", "16 fl oz carton", 2, {}),
    "butter": ("Butter", "Dairy & eggs", "tbsp", "1 lb (32 tbsp)", 32, {"staple": True, "have_it": True}),
    "pasta": ("Penne", "Pasta & grains", "oz", "16 oz box", 16, {}),
    "rice": ("Long-grain rice", "Pasta & grains", "cup", "2 lb bag", 4.5, {}),
    "tomatoes": ("Crushed tomatoes", "Jars & cans", "oz", "28 oz can", 28, {}),
    "beans": ("Black beans", "Jars & cans", "count", "15 oz can", 1, {}),
    "onion": ("Yellow onions", "Produce", "count", "3 lb bag", 6, {}),
    "peppers": ("Bell peppers", "Produce", "count", "3 ct", 3, {}),
    "spinach": ("Baby spinach", "Produce", "oz", "5 oz box", 5, {}),
    "garlic": ("Garlic", "Produce", "clove", "1 head (about 10 cloves)", 10, {}),
    "salt": ("Salt", "Spices & baking", "tsp", "26 oz box", 120, {"staple": True, "have_it": True}),
}  # fmt: skip

# id: name, servings, effort, list, protein, time, lines [(item, amount, wording, choice, usual)]
RECIPES: dict[str, tuple[Any, ...]] = {
    "bake": ("Penne and Spinach Bake", 8, "Medium", "Favorites", "Vegetarian", "1 hr (20 min prep, 40 min bake)", [
        ("pasta", 16, "1 lb penne"), ("tomatoes", 28, "1 (28 oz) can crushed tomatoes"), ("spinach", 5, "5 oz baby spinach"), ("cheddar", 8, "2 cups shredded cheddar (about 8 oz)"),
        ("parmesan", 2, "½ cup grated parmesan (about 2 oz)"), ("garlic", 3, "3 cloves garlic, minced"), ("salt", 1, "1 tsp salt")]),
    "skillet": ("Creamy Chicken Skillet", 4, "Low", "Favorites", "Chicken", "35 minutes", [
        ("chicken", 2, "2 lb chicken thighs"), ("cream", 1, "1 cup heavy cream"), ("spinach", 3, "3 oz baby spinach"), ("garlic", 4, "4 cloves garlic, sliced"), ("butter", 2, "2 tbsp butter")]),
    "chili": ("Weeknight Chili", 6, "Medium", "To try", "Beef", "50 min", [
        ("beef", 1, "1 lb ground meat", "Meat: Beef", True), ("venison", 1, "1 lb ground meat", "Meat: Venison", False), ("beans", 2, "2 (15 oz) cans black beans"), ("tomatoes", 28, "1 (28 oz) can crushed tomatoes"),
        ("onion", 1, "1 yellow onion, diced"), ("peppers", 2, "2 bell peppers, diced"), ("cheddar", 4, "1 cup shredded cheddar (4 oz)")]),
    "stuffed": ("Stuffed Peppers", 6, "High", "Bulk", "Venison", "1 hour 15 minutes", [
        ("venison", 1, "1 lb ground venison"), ("peppers", 6, "6 bell peppers"), ("rice", 1, "1 cup rice"), ("tomatoes", 14, "half a 28 oz can crushed tomatoes (14 oz)"), ("cheddar", 6, "1½ cups shredded cheddar (6 oz)")]),
    "bowls": ("Black Bean Rice Bowls", 4, "Low", "To try", "Vegetarian", "25 min", [
        ("rice", 1.5, "1½ cups rice"), ("beans", 2, "2 cans black beans"), ("peppers", 1, "1 bell pepper, sliced"), ("onion", 0.5, "½ yellow onion")]),
    "shake": ("Single Smoothie", 1, "Low", "Bulk", None, "5 min", [("spinach", 1, "1 oz spinach"), ("cream", 0.25, "¼ cup cream")]),
}  # fmt: skip
STEPS = ["Heat the oven to 400°F and salt a pot of water.", "Cook the garlic for 1 minute, then add everything but the cheese.", "# To finish", "Top with the cheese and bake for 20 minutes."]


def week_of(day: date) -> date:
    """The Monday of a day's week."""
    return day - timedelta(days=day.weekday())


def meal(key: str, day: date, recipe: str | None, slot: str = "Confirmed", **extra: Any) -> dict[str, Any]:
    """One dinner on a date."""
    title = RECIPES[recipe][0] if recipe else "Leftovers"
    return {
        "id": key, "week": week_of(day).isoformat(), "day": DAYS[day.weekday()], "slot": slot, "type": "Cook" if recipe else "Leftovers", "title": title, "recipe": recipe, "servings": None,
        "already_bought": False, "carried": False, "cooked": False, "rating": None, "why": None, **({"option": slot} if slot in ("Low", "Medium", "High") else {}), **extra,
    }  # fmt: skip


def kitchen(today: date) -> dict[str, Any]:
    """The whole kitchen, as a file that can be loaded."""
    monday = week_of(today)
    free = [monday + timedelta(days=index) for index in range(7) if monday + timedelta(days=index) not in (today, today + timedelta(days=1))]
    meals = [
        meal("tonight", today, "skillet"), meal("tomorrow", today + timedelta(days=1), "stuffed"), meal("bake", free[0], "bake"),
        meal("idea-chili", free[1], "chili", "Medium"), meal("idea-bowls", free[1], "bowls", "Low"), meal("idea-stuffed", free[2], "stuffed", "High"),
        meal("old", monday - timedelta(days=5), "bake", cooked=True, rating="Make again"),
    ]  # fmt: skip
    return {
        "format": "family_kitchen", "version": 1, "shopping_week": monday.isoformat(), "meals": meals, "approvals": {}, "carts": {}, "sizes": {}, "extra": {"recipes": [], "house": {}, "past": []},
        "ingredients": [
            {"id": key, "name": name, "category": aisle, "unit": unit, "package": package, "package_size": holds, "on_hand": None, "have_it": False, "staple": False, "size_checked": False, "keeps": None, "price": None, "notes": None, **extra}
            for key, (name, aisle, unit, package, holds, extra) in ITEMS.items()
        ],
        "recipes": [
            {
                "id": key, "name": name, "servings": servings, "batch": None, "effort": effort, "tier": tier, "meal_types": ["Snack"] if key == "shake" else ["Dinner"], "protein": protein, "total_time": total,
                "source": "Made up", "source_link": None, "pairs_with": None, "nutrition": {}, "notion_url": None, "about": f"A made-up recipe for {name.lower()}.", "steps": STEPS, "notes": ["Freezes well."],
                "written": list(dict.fromkeys(line[2] for line in lines)), "photo": None,
                "lines": [{"ingredient": line[0], "qty": line[1], "as_written": line[2], "checked": True, **({"choice": line[3], "usual": line[4]} if len(line) > 3 else {})} for line in lines],
            }
            for key, (name, servings, effort, tier, protein, total, lines) in RECIPES.items()
        ],
    }  # fmt: skip
