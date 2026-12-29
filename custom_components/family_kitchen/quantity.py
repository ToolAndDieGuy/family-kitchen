"""Read a recipe's own wording and compare it with the amount stored for shopping.

No Home Assistant imports, so this can be tested on its own.
"""

from __future__ import annotations

import re
from statistics import median

_VULGAR = {"¼": 0.25, "½": 0.5, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 0.125, "⅜": 0.375, "⅝": 0.625, "⅞": 0.875, "⅙": 1 / 6, "⅕": 0.2}
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "half": 0.5}

# Teaspoons for volume, ounces for weight.
VOLUME = {"tsp": 1.0, "tbsp": 3.0, "cup": 48.0, "ml": 0.202884, "l": 202.884, "quart": 192.0, "pint": 96.0, "gallon": 768.0, "floz": 6.0}
WEIGHT = {"oz": 1.0, "lb": 16.0, "g": 0.035274, "kg": 35.274}
_ALIASES = {
    "teaspoon": "tsp", "teaspoons": "tsp", "tsp": "tsp",
    "tablespoon": "tbsp", "tablespoons": "tbsp", "tbsp": "tbsp", "tbs": "tbsp",
    "cup": "cup", "cups": "cup", "quart": "quart", "quarts": "quart", "pint": "pint", "pints": "pint", "qt": "quart", "pt": "pint",
    "gallon": "gallon", "gallons": "gallon", "gal": "gallon", "floz": "floz",
    "ounce": "oz", "ounces": "oz", "oz": "oz", "pound": "lb", "pounds": "lb", "lb": "lb", "lbs": "lb",
    "gram": "g", "grams": "g", "g": "g", "kg": "kg", "ml": "ml", "l": "l",
    "clove": "clove", "cloves": "clove", "stalk": "stalk", "stalks": "stalk", "rib": "stalk", "ribs": "stalk", "scoop": "scoop",
}  # fmt: skip
_NUM = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d*\.\d+|\d+\s*[¼½¾⅓⅔⅛⅜⅝⅞⅙⅕]|\d+|[¼½¾⅓⅔⅛⅜⅝⅞⅙⅕])"
_AMOUNT = re.compile(rf"(?P<a>{_NUM})(?:\s*(?:-|–|to)\s*(?P<b>{_NUM}))?[\s-]*(?P<unit>[A-Za-z]+)?")

_LEADS = re.compile(rf"\s*{_NUM}")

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


def from_wording(text: str, unit: str) -> float | None:
    """The amount a wording gives, in this unit, when it can only be read one way."""
    found = amounts(text)
    if len(found) != 1:
        return None
    _, high, written = found[0]
    if not written:
        # "2 eggs" and "2 garlic cloves" count things. "2 cans of beans" isn't 2 oz, and "2 dozen" isn't 2.
        counted = unit == "count" or (unit in ("clove", "stalk", "scoop") and re.search(rf"\b{unit}s?\b", text, re.I))
        return high if counted and "dozen" not in text.lower() else None
    value = convert(high, written, unit)
    return None if value is None else round(value, 3)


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


_IGNORE = set(
    ["a", "an", "and", "or", "of", "the", "to", "for", "in", "with", "cup", "tbsp", "tsp", "tablespoon", "teaspoon", "oz", "ounce", "lb", "pound", "g", "ml", "kg", "large", "small", "medium", "fresh", "freshly", "chopped", "minced", "sliced", "diced", "grated", "shredded", "finely", "ground", "dried", "dry", "about", "plus", "more", "taste", "cut", "into", "inch", "can", "package", "pack", "packet", "low", "sodium", "unsalted", "room", "temperature", "melted", "peeled", "divided", "your", "choice", "if", "any", "other", "as", "each", "needed", "from", "on", "piece", "thinly", "roughly", "halved", "one", "two", "three", "four", "boneless", "skinless", "light", "brown", "white", "red", "yellow", "green", "whole", "all", "purpose", "extra", "virgin", "see", "note", "below", "you", "use", "used", "box", "bag", "jar", "bottle", "slice", "strip", "clove", "head", "stalk", "sprig", "handful", "store", "bought", "homemade", "good", "quality", "lean", "drained", "rinsed", "cooked", "frozen", "thawed", "uncooked"]
)
_SAME = {"chile": "chili", "chily": "chili", "stock": "broth", "cornflour": "cornstarch", "yoghurt": "yogurt"}
# Always in the kitchen, or not something to buy for a recipe.
_NEVER_MISSING = re.compile(
    r"\bsalt\b|\bwater\b|\bice\b|cooking spray|\boptional\b|\bgarnish\b|\b(?:for|to) serv|^toppings?\b|^\*"
    r"|(?:black|ground|cracked|white) pepper\b|^\W*pepper\b|\bpepper to taste|mixture \(above\)",
    re.I,
)


def _words(text: str | None) -> set[str]:
    out = set()
    for word in re.findall(r"[a-zà-ÿ]+", (text or "").lower()):
        if word.endswith("ies"):
            word = word[:-3] + "y"
        elif word.endswith("oes"):
            word = word[:-2]
        elif word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        word = _SAME.get(word, word)
        if len(word) > 2 and word not in _IGNORE:
            out.add(word)
    return out


def unlisted(written: list[str], lines: list[str]) -> list[str]:
    """Ingredients in the recipe's own list that share no telling word with any shopping line.

    lines: each shopping line's wording and ingredient name together. Deliberately
    forgiving, because one shopping line often covers an ingredient used twice.
    """
    known = set().union(*(_words(line) for line in lines)) if lines else set()
    plain_known = {word for line in lines for word in re.findall(r"[a-zà-ÿ]+", line.lower())}
    out = []
    for text in written:
        if text.startswith("# ") or _NEVER_MISSING.search(text):
            continue
        words = _words(text)
        if (words and not words & known) or (not words and not {w for w in re.findall(r"[a-zà-ÿ]{3,}", text.lower())} & plain_known):
            out.append(text)
    return out


def to_buy(text: str) -> bool:
    """Whether this wording is something a recipe has to be shopped for."""
    return not _NEVER_MISSING.search(text)


def names(item: str, text: str) -> bool:
    """Whether the wording names this ingredient: “3 garlic cloves, minced” names Garlic."""
    wanted = _words(item)
    return wanted <= _words(text) if wanted else item.lower() in text.lower()


def overlap(line: str, text: str) -> float:
    """How much two wordings have in common, from 0 to 1."""
    a, b = _words(line), _words(text)
    return len(a & b) / len(a | b) if a and b else 0.0


def scale(was: str, text: str) -> float | None:
    """How many times as much the new wording asks for. None when that can't be told for sure."""
    old, new = amounts(was), amounts(text)
    if old == new:
        return 1
    if not old or not new:
        return None
    different = [at for at, pair in enumerate(zip(old, new, strict=False)) if pair[0] != pair[1]]
    if len(old) == len(new) and len(different) == 1:
        # “1 (8-ounce) block” to “2 (8-ounce) blocks”: only the count moved.
        at = different[0]
    elif _LEADS.match(was) and _LEADS.match(text) and not re.search(r"\bplus\b|\+", f"{was} {text}", re.I) and old[0][2] and new[0][2]:
        # “1½ lb salmon, cut into 4 slices” to “3 lb salmon”: what it opens with is how much.
        at = 0
    else:
        return None
    (_, before, unit), (_, after, target) = old[at], new[at]
    turned = convert(after, target, unit)
    if not before or turned is None or (not unit and at == 0 and _plain_unit(was) != _plain_unit(text)):
        return None
    return turned / before


def _plain_unit(text: str) -> str:
    """The word straight after the amount, such as can or bunch."""
    found = _AMOUNT.search(text)
    return re.sub(r"(?:es|s)$", "", (found["unit"] or "").lower()) if found else ""


def suggest(text: str, ingredients: list[dict]) -> dict:
    """A starting point for putting this wording on the shopping side."""
    words = _words(text)
    every = {w for w in re.findall(r"[a-zà-ÿ]+", text.lower())}
    best = None
    for item in ingredients:
        name = _words(item["name"])
        if name and name <= words:
            full = {w for w in re.findall(r"[a-zà-ÿ]+", item["name"].lower())}
            score = (len(name), len(full & every) - len(full - every))
            if best is None or score > best[0]:
                best = (score, item)
    # "Dried dill" must not quietly become "Fresh dill".
    if best and ({"dried", "fresh", "ground", "frozen", "canned"} & every) ^ ({"dried", "fresh", "ground", "frozen", "canned"} & {w for w in re.findall(r"[a-z]+", best[1]["name"].lower())}):
        best = None
    # "Crust (book p.25)" has no amount: only one that opens the wording counts.
    found = amounts(text) if re.match(rf"\s*(?:{_NUM}|(?:{'|'.join(_WORDS)})\b)", text, re.I) else []
    _, high, unit = found[0] if found else (None, None, "")
    if best:
        item = best[1]
        qty = convert(high, unit, item["unit"]) if found and (unit or item["unit"] == "count") else None
        if found and not unit and item["unit"] == "count":
            qty = high
        return {"ingredient": item["id"], "name": item["name"], "qty": qty and round(qty, 3), "unit": item["unit"]}
    name = re.sub(r"\([^)]*\)", "", text)
    name = _AMOUNT.sub(lambda m: "" if _ALIASES.get((m["unit"] or "").lower()) or not m["unit"] else m["unit"], name, count=1)
    name = re.sub(r"^\W*(?:dash|dashes|pinch|pinches|splash|drops?)\s+(?:of\s+)?", "", name, flags=re.I)
    name = re.split(r",|\bto taste\b", name)[0].strip(" .-–*")
    return {"ingredient": None, "name": name[:1].upper() + name[1:], "qty": high, "unit": unit or "count"}


def minutes(text: str | None) -> int | None:
    """How long a recipe takes, from its own words: “1 hr (20 min prep)” is 60."""
    if not text:
        return None
    lead, _, rest = text.partition("(")

    def read(part: str) -> int:
        total = 0.0
        for amount, _, kind in re.findall(rf"({_NUM})(\s*(?:-|–|to)\s*{_NUM})?[\s-]*(hours?|hrs?|h|minutes?|mins?|m)\b", part, re.I):
            total += number(amount) * (60 if kind.lower().startswith("h") else 1)
        return round(total)

    found = read(lead) or read(rest)
    # “30 min (10 min prep, 20 min cook, plus 30 min simmer)” takes an hour.
    if found and (more := re.search(r"\bplus\b(.*)", rest, re.I)):
        found += read(more[1])
    return found or None


_NICE = [(0, ""), (1 / 8, "⅛"), (1 / 6, "⅙"), (1 / 4, "¼"), (1 / 3, "⅓"), (3 / 8, "⅜"), (1 / 2, "½"), (5 / 8, "⅝"), (2 / 3, "⅔"), (3 / 4, "¾"), (5 / 6, "⅚"), (7 / 8, "⅞"), (1, "")]


def nice(value: float) -> str:
    """A number the way a recipe writes it: 1½, ⅓, 12."""
    whole = int(value + 1e-9)
    part, sign = min(_NICE, key=lambda pair: abs(value - whole - pair[0]))
    if abs(value - whole - part) > 0.02 and value < 20:
        return plain(value)
    whole += part == 1
    return f"{whole or ''}{sign}" or "0"


def rescale(text: str, by: float) -> str | None:
    """The wording of an ingredient for more or less of the recipe. None when it names no amount.

    The amount it opens with changes, and so does the same amount said another way: “1 cup (about
    4 oz)”, “2 tbsp plus 1 tsp”. The size of each one doesn't: “2 (8 oz) blocks”, “4 steaks, 1 inch thick”.
    """
    if text.startswith("# "):
        return None
    first = re.match(rf"\s*(?:about\s+)?(?:({_NUM})|({'|'.join(_WORDS)})\b)", text, re.I)
    if not first:
        return None
    numbers = list(_AMOUNT.finditer(text))
    out, at = [], 0
    if first[2]:
        out.append(text[: first.start(2)] + nice(_WORDS[first[2].lower()] * by))
        at = first.end(2)
        measured = True  # “half cup”: what follows goes by the same rules
    else:
        measured = bool(numbers) and _ALIASES.get((numbers[0]["unit"] or "").lower(), "") in {*VOLUME, *WEIGHT}
    for index, match in enumerate(numbers):
        if match.start() < at:
            continue
        unit = _ALIASES.get((match["unit"] or "").lower(), "")
        before = text[: match.start()]
        opens = index == 0 and not first[2]
        again = measured and unit in {*VOLUME, *WEIGHT} and re.search(r"(?:\(\s*(?:about\s+|or\s+)?|\bplus\s+|\+\s*|/\s*|\bor\s+|\babout\s+)$", before, re.I)
        if not opens and not again:
            continue
        said = nice(number(match["a"]) * by)
        if match["b"]:
            said += f"{text[match.end('a') : match.start('b')]}{nice(number(match['b']) * by)}"
        out.append(text[at : match.start()] + said)
        at = match.end("b") if match["b"] else match.end("a")
    return "".join(out) + text[at:] if out else None
