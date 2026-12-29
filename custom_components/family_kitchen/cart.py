"""Check a filled store cart against the approved list.

The AI app only reports what the store's page says: the product, the size on its
label and how many. All the arithmetic happens here. No Home Assistant imports.
"""

from __future__ import annotations

import re
from typing import Any

from .quantity import VOLUME, WEIGHT, amounts, convert, plain

type Data = dict[str, Any]

_FLUID = re.compile(r"\bfl(?:uid)?\.?\s*(?:oz|ounces?)\b\.?", re.I)
_COUNT = re.compile(r"(\d+)\s*-?\s*(?:ct|count|pk|pack|pc|pcs|pieces?|ea|each)\b", re.I)
_DOZEN = re.compile(r"(\d+|half|a|one)?\s*-?\s*\bdozen\b", re.I)
# "4 x 4 oz", "6 pack, 12 fl oz", "2 ct / 8 oz each"
_MULTI = re.compile(r"(\d+)\s*(?:x|×|(?:-?\s*(?:ct|count|pk|pack)\b\.?)\s*[,/(x×-]?)\s*(?=\d)", re.I)
_SINGLE = re.compile(r"\b(?:each|ea|loose|single|bunch|head|loaf|bulb|sold loose)\b", re.I)
_PER_POUND = re.compile(r"^\s*(?:per|/|by the)\s*(?:lb|pound)\b", re.I)
# Rounding on labels ("about 7 oz") shouldn't raise a flag.
ALLOW = 0.03
SHORT, MISSING, OVER, SIZE, SWAP, EXTRA, OK = "short", "missing", "over", "size", "swap", "extra", "ok"


def measured(label: str) -> list[tuple[float, str]]:
    """Every weight or volume on a label, multipacks multiplied out."""
    text = _FLUID.sub("floz", label)
    times = 1
    if multi := _MULTI.search(text):
        times = int(multi[1])
        text = text[multi.end() :]
    return [(low * times, unit) for low, _, unit in amounts(text) if low > 0 and (unit in VOLUME or unit in WEIGHT)]


def per_pound(label: str) -> bool:
    """Whether something is sold by the pound."""
    return bool(_PER_POUND.search(label))


def package_holds(label: str, unit: str, usual_label: str | None, usual_holds: float) -> float | None:
    """How much one package holds, in the list's unit, from the size on its label.

    First by reading it straight off. Otherwise by comparing with the package the
    list expects: if a 16 oz box is 2.5 cups, a 12 oz box is 1.875. None when the
    label doesn't say enough.
    """
    if _PER_POUND.search(label):
        label = "1 lb"
    found_on = measured(label)
    for value, written in found_on:
        # An ounce on a carton of broth may be written either way.
        same = "oz" if written == "floz" and unit == "oz" else written
        if (found := convert(value, same, unit)) is not None:
            return found
    if unit == "count":
        if dozen := _DOZEN.search(label):
            return 12 * {"half": 0.5}.get((dozen[1] or "1").lower(), float(dozen[1]) if (dozen[1] or "").isdigit() else 1.0)
        if count := _COUNT.search(label):
            return float(count[1])
    usual = usual_label or ""
    for value, written in found_on:
        for expected, usual_unit in measured(usual):
            pair = ("oz", "oz") if {written, usual_unit} == {"oz", "floz"} else (written, usual_unit)
            if (ratio := convert(value, *pair)) is not None:
                return ratio / expected * usual_holds
    if " ".join(label.lower().split()) == " ".join(usual.lower().split()):
        return usual_holds
    if not found_on and _SINGLE.search(label) and (_SINGLE.search(usual) or re.match(r"\s*1\s", usual)) and not measured(usual):
        return usual_holds
    # Loose peppers are sold one at a time, whatever bag the list expected.
    if unit == "count" and not found_on and re.fullmatch(r"\s*(?:sold\s+|priced\s+)?(?:each|ea|loose|single)\.?\s*", label, re.I):
        return 1.0
    return None


def _say(amount: float, unit: str) -> str:
    return plain(amount) if unit == "count" else f"{plain(amount)} {unit}"


def asked(line: Data) -> str:
    """The packages of a list's line in words, such as "1 × 16 oz + 1 × 8 oz"."""
    if line.get("products"):
        return " + ".join(f"{product['count']} each" if product["size"].lower() == "each" else f"{product['count']} × {product['size']}" for product in line["products"])
    return f"{line['packages']} × {line['package']}"


def _describe(product: Data) -> str:
    return f"{plain(product['count'])} × {product['product']} ({product['size']})"


def check(approved: Data, reported: list[Data]) -> Data:
    """Compare what is in the cart with the frozen list.

    reported: [{item, product, size, count, substitute, note}], where item is the name
    on the list. Something that couldn't be found is left out or has count 0.
    """
    by_name: dict[str, list[Data]] = {}
    for product in reported:
        by_name.setdefault(product["item"].strip().lower(), []).append(product)
    lines = []
    for want in approved["buy"]:
        products = by_name.pop(want["name"].lower(), [])
        notes = "; ".join(p["note"] for p in products if p.get("note"))
        inside = [p for p in products if p["count"] > 0]
        line = {"ingredient": want["ingredient"], "name": want["name"], "asked": asked(want), "got": "; ".join(_describe(p) for p in inside), "note": notes, "learn": None}
        lines.append({**line, **_judge(want, inside)})
    extras = [{"name": p["item"], "got": _describe(p)} for left in by_name.values() for p in left if p["count"] > 0]
    return {"lines": lines, "extras": extras}


def _judge(want: Data, inside: list[Data]) -> Data:
    unit = want["unit"]
    need = max(0.0, want["need"] - (want.get("on_hand") or 0))
    if not inside:
        return {"status": MISSING, "text": f"Not in the cart. The dinners need {_say(need, unit)}."}
    holds = [package_holds(p["size"], unit, want["package"], want["package_size"]) for p in inside]
    if any(size is None for size in holds):
        return {"status": SIZE, "text": f"Couldn't work out how much this is. The list asked for {asked(want)}."}
    amounts_in = [size * p["count"] for size, p in zip(holds, inside, strict=True) if size is not None]
    got = sum(amounts_in)
    out: Data = {}
    if len(inside) == 1 and holds[0] and abs(holds[0] / want["package_size"] - 1) > ALLOW and not inside[0].get("substitute"):
        # Someone can keep this size for later lists with one tap.
        out["learn"] = {"package": inside[0]["size"], "package_size": round(holds[0], 3)}
    if got < need * (1 - ALLOW):
        return {**out, "status": SHORT, "text": f"Too little: {_say(got, unit)} in the cart, and the dinners need {_say(need, unit)}."}
    # One fewer of the smallest package would still be enough.
    whole = [size for size, p in zip(holds, inside, strict=True) if size is not None and (p["count"] >= 2 or len(inside) > 1)]
    if whole and got - min(whole) >= need * (1 - 1e-6):
        return {**out, "status": OVER, "text": f"More than needed: {_say(got, unit)} in the cart, and the dinners need {_say(need, unit)}."}
    if got > want["packages"] * want["package_size"] * 1.75:
        return {**out, "status": OVER, "text": f"A much bigger package than the list asked for: {_say(got, unit)}, and the dinners need {_say(need, unit)}."}
    if any(p.get("substitute") for p in inside):
        return {**out, "status": SWAP, "text": "Something else was put in instead. Check that it works for you."}
    return {**out, "status": OK, "text": ""}
