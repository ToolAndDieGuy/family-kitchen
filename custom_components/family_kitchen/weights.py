"""How much of something an ounce is, when the label gives a weight and the kitchen counts spoons or pieces.

Kitchen averages, so whatever comes from here is marked as an estimate. A size someone typed in
goes before it. No Home Assistant imports.
"""

from __future__ import annotations

import re

from .quantity import VOLUME, WEIGHT, convert

# Teaspoons in an ounce, mostly from a food service conversion chart.
_TSP_PER_OZ = {
    r"allspice": 14.3,
    r"(?:black |white )?pepper": 12,
    r"(?:black )?peppercorns?": 10.5,
    r"cardamom": 14.5,
    r"cayenne(?: pepper)?": 13.5,
    r"(?:red )?(?:chili|chile|pepper) flakes": 17,
    r"(?:(?:ancho|chipotle) )?(?:chili|chile) powder|(?:ancho|chipotle) powder": 12.75,
    r"cinnamon": 11.75,
    r"cloves": 13,
    r"coriander": 14.3,
    r"cream of tartar": 7.5,
    r"cumin": 14.2,
    r"curry powder": 13.2,
    r"dill seeds?": 13,
    r"dried basil": 36,
    r"dried cilantro": 47,
    r"dried dill(?: weed)?": 28,
    r"dried marjoram": 34,
    r"(?:dried )?oregano": 28,
    r"dried parsley": 70,
    r"dried rosemary": 27,
    r"dried tarragon": 37,
    r"dried thyme": 21,
    r"garlic powder": 10.7,
    r"garlic salt": 6,
    r"ginger": 14.75,
    r"italian seasoning": 30,
    r"(?:mustard powder|dry mustard|mustard)": 14,
    r"nutmeg": 12.4,
    r"onion powder": 12.8,
    r"(?:(?:smoked|sweet|hot) )?paprika": 12.5,
    r"parsley": 24,  # fresh and chopped: a 2 oz bunch is about 16 tbsp
    r"poppy seeds?": 10,
    r"(?:fine |pink )?(?:sea )?salt": 4.75,
    r"turmeric": 12,
}
# These are only spooned like the table says when they are ground. Fresh ginger and jarred mustard aren't.
_GROUND_ONLY = re.compile(r"cloves|ginger|mustard|coriander")
# Ounces in one, for a medium one.
_OZ_EACH = {
    r"lemons?": 4,
    r"limes?": 2.5,
    r"(?:navel )?oranges?": 6,
    r"(?:(?:red|yellow|white|sweet) )?onions?": 5.3,
    r"(?:(?:red|green|yellow|orange) )?bell peppers?": 4,
    r"tomato(?:es)?": 5.3,
    r"(?:sweet )?apples?": 4.6,
    r"zucchini|yellow squash": 5.3,
}
# A 2 oz head has about 10 cloves.
_CLOVES_PER_OZ = 5


def _find(table: dict[str, float], name: str) -> float | None:
    return next((value for pattern, value in table.items() if re.fullmatch(pattern, name)), None)


def in_unit(name: str, value: float, written: str, unit: str) -> float | None:
    """About how much of the unit this weight of an ingredient is. None for anything that isn't in the tables."""
    ounces = convert(value, written, "oz") if written in WEIGHT else None
    if ounces is None:
        return None
    said = re.sub(r"\([^)]*\)", " ", name.lower())
    ground = bool(re.search(r"\b(?:ground|powder|dry)\b", said))
    plain = " ".join(re.sub(r"\b(?:ground|whole|fresh)\b|,", " ", said).split())
    if unit in VOLUME:
        if _GROUND_ONLY.fullmatch(plain) and not ground:
            return None
        spoons = _find(_TSP_PER_OZ, plain)
        return None if spoons is None else convert(ounces * spoons, "tsp", unit)
    if unit == "clove" and plain == "garlic":
        return ounces * _CLOVES_PER_OZ
    if unit == "count" and (each := _find(_OZ_EACH, plain)):
        # A bag never holds half a lemon, and one too few is safer than one too many.
        return float(max(1, int(ounces / each + 0.01)))
    return None
