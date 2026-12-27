"""Read a recipe's own wording and compare it with the amount stored for shopping.

No Home Assistant imports, so this can be tested on its own.
"""

from __future__ import annotations

import re
from statistics import median

_VULGAR = {"¼": 0.25, "½": 0.5, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 0.125, "⅜": 0.375, "⅝": 0.625, "⅞": 0.875, "⅙": 1 / 6, "⅕": 0.2}
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "half": 0.5}

# Teaspoons for volume, ounces for weight.
VOLUME = {"tsp": 1.0, "tbsp": 3.0, "cup": 48.0, "ml": 0.202884, "l": 202.884, "quart": 192.0, "pint": 96.0}
WEIGHT = {"oz": 1.0, "lb": 16.0, "g": 0.035274, "kg": 35.274}
_ALIASES = {
    "teaspoon": "tsp", "teaspoons": "tsp", "tsp": "tsp",
    "tablespoon": "tbsp", "tablespoons": "tbsp", "tbsp": "tbsp", "tbs": "tbsp",
    "cup": "cup", "cups": "cup", "quart": "quart", "quarts": "quart", "pint": "pint", "pints": "pint",
    "ounce": "oz", "ounces": "oz", "oz": "oz", "pound": "lb", "pounds": "lb", "lb": "lb", "lbs": "lb",
    "gram": "g", "grams": "g", "g": "g", "kg": "kg", "ml": "ml", "l": "l",
    "clove": "clove", "cloves": "clove", "stalk": "stalk", "stalks": "stalk", "rib": "stalk", "ribs": "stalk", "scoop": "scoop",
}  # fmt: skip
_NUM = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d*\.\d+|\d+\s*[¼½¾⅓⅔⅛⅜⅝⅞⅙⅕]|\d+|[¼½¾⅓⅔⅛⅜⅝⅞⅙⅕])"
_AMOUNT = re.compile(rf"(?P<a>{_NUM})(?:\s*(?:-|–|to)\s*(?P<b>{_NUM}))?[\s-]*(?P<unit>[A-Za-z]+)?")

# How far the stored amount may sit from the wording before it is questioned.
TOLERANCE = 0.12


def number(text: str) -> float:
    """Turn '2 3/4', '1½' or '0.5' into a number."""
    text = text.strip()
    total = 0.0
    for char, value in _VULGAR.items():
        if char in text:
            total += value
            text = text.replace(char, " ")
    for part in text.split():
        if "/" in part:
            top, bottom = part.split("/")
            total += float(top) / float(bottom) if float(bottom) else 0.0
        else:
            total += float(part)
    return total


def amounts(text: str | None) -> list[tuple[float, float, str]]:
    """Every amount in the wording, as (low, high, unit). Unit is '' when none is given."""
    found = []
    text = re.sub(r"\b(" + "|".join(_WORDS) + r")\b(?=\s+\d|\s+[a-z])", lambda m: str(_WORDS[m[1].lower()]), text or "", flags=re.I)
    for match in _AMOUNT.finditer(text):
        low = number(match["a"])
        high = number(match["b"]) if match["b"] else low
        found.append((low, high, _ALIASES.get((match["unit"] or "").lower(), "")))
    return found


def convert(value: float, unit: str, target: str) -> float | None:
    """Convert between units of the same kind. None when they are not the same kind."""
    for table in (VOLUME, WEIGHT):
        if unit in table and target in table:
            return value * table[unit] / table[target]
    return value if unit == target else None


def check_wording(text: str | None, qty: float | None, unit: str | None) -> str | None:
    """Say what the wording works out to when it disagrees with the stored amount.

    Only speaks up when the wording gives an amount of the same kind as the
    ingredient's unit, so 'one 14 oz can' against ounces is checked and
    '1 cup' against ounces is left to the comparison between recipes.
    """
    if qty is None or not unit or not text:
        return None
    found = amounts(text)
    same = []
    for low, high, written in found:
        a, b = convert(low, written, unit), convert(high, written, unit)
        if a is not None and b is not None:
            same.append((a, b))
    if not same:
        return None
    # "2 tsp + 1/2 tsp" adds up; "3 (8 oz) blocks" multiplies by a bare count.
    counts = [low for low, _, written in found if written not in VOLUME and written not in WEIGHT and low >= 1]
    ways = [(a * n, b * n) for a, b in same for n in counts]
    leads = found[0][2] not in VOLUME and found[0][2] not in WEIGHT
    each = counts and leads and re.search(r"\beach\b|^\W*(?:\d+|" + "|".join(_WORDS) + r")\s+(?:[a-z]+\s*\(\s*)?\d[\d./\s]*-?\s*(?:oz|ounce|lb|pound|g)", text, re.I)
    if not each:
        # "Three 8 oz blocks" and "4 steaks (8 oz each)" only mean the multiplied amount.
        ways += [*same, (sum(a for a, _ in same), sum(b for _, b in same))]
    if any(a * (1 - TOLERANCE) <= qty <= b * (1 + TOLERANCE) for a, b in ways):
        return None
    # "3 tbsp, plus more for the dish": rounding up is right, falling short is not.
    if re.search(r"\bplus\b", text, re.I) and qty >= same[0][0]:
        return None
    return f"{plain(same[0][0] * (counts[0] if each else 1))} {unit}"


def plain(value: float) -> str:
    """Write a number without trailing zeros."""
    return f"{round(value, 2):g}"


def volume_ratios(rows: list[tuple[str, float, str, str]]) -> dict[str, tuple[float, float]]:
    """Find amounts that disagree with other recipes using the same ingredient.

    rows: (row key, stored qty, wording, ingredient). Compares stored amount per
    teaspoon of wording. Returns {row key: (stored qty, usual qty)} for the odd ones out.
    """
    groups: dict[tuple[str, str], list[tuple[str, float, float]]] = {}
    for key, qty, text, ingredient in rows:
        if len(amounts(text)) != 1:
            continue  # "2 cans (15 oz)": the wording check handles these
        for kind, table in (("v", VOLUME), ("w", WEIGHT)):
            same = [low * table[unit] for low, high, unit in amounts(text) if unit in table and low == high]
            if len(same) == 1 and same[0] > 0 and qty:
                groups.setdefault((ingredient, kind), []).append((key, qty, same[0]))
    odd = {}
    for group in groups.values():
        if len(group) < 3:
            continue
        usual = median(qty / size for _, qty, size in group)
        for key, qty, size in group:
            if not 0.7 <= (qty / size) / usual <= 1.45:
                odd[key] = (qty, usual * size)
    return odd
