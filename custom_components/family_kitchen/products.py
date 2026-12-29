"""What the store sells: brands, sizes and prices, and which packages to buy.

Every ingredient can have several sizes on file, each with a price and the day it was
looked up. No Home Assistant imports, so every rule here can be tested on its own.
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
import io
import math
import re
from typing import Any
import uuid

from . import cart, quantity

type Data = dict[str, Any]

STORE_BRAND = "Meijer"
# Loose produce mostly has no brand, and store pages have many ways to say so.
NO_BRAND = "No brand"
_NO_BRAND = re.compile(r"(?:non|not|un|no)?[\s-]*brand(?:ed|less)?|none|generic|n/?a|", re.I)
SETTINGS: Data = {"brand": STORE_BRAND, "stale_days": 30, "servings": 2.5, "dinner_time": "18:00"}
HISTORY_KEPT = 12
# What the store didn't have last time isn't worth asking about every month.
NOT_FOUND_DAYS = 90
MOVED = 0.15
# Prices this close count as the same, and the choice with less left over wins.
CLOSE = 0.05
MOST_OF_ONE = 60


def setting(data: Data, key: str) -> Any:
    """One of the kitchen's settings."""
    return (data.get("settings") or {}).get(key, SETTINGS[key])


def tidy(text: Any) -> str:
    """Text without stray spaces."""
    return " ".join(str(text or "").split())


def same(a: Any, b: Any) -> bool:
    """Whether two names are the same but for capitals and spaces."""
    return tidy(a).lower() == tidy(b).lower()


def brand_name(text: Any) -> str:
    """A brand as it's kept, with one name for everything that has none."""
    brand = tidy(text)
    return NO_BRAND if _NO_BRAND.fullmatch(brand) else brand


def brand_of(data: Data, item: Data) -> str:
    """The brand this ingredient is bought in."""
    return item.get("brand") or setting(data, "brand")


def fits_brand(data: Data, item: Data, brand: str) -> bool:
    """Whether a product of this brand is one we'd buy.

    What has no brand goes with the usual one: that's how loose garlic is sold. It doesn't
    stand in for a brand someone chose.
    """
    wanted = brand_of(data, item)
    return same(brand, wanted) or (same(brand, NO_BRAND) and same(wanted, setting(data, "brand")))


def on_sale_here(data: Data, item: Data) -> list[Data]:
    """The sizes the list may choose from: the ingredient's brand, in stock, and with a size that could be read."""
    if item.get("pinned"):
        return []
    return [size for size in item.get("sizes") or [] if fits_brand(data, item, size["brand"]) and size.get("holds") and not size.get("gone") and size.get("available") is not False]


def _pounds(label: str, holds: float | None, unit: str) -> float | None:
    if cart.per_pound(label):
        return 1.0
    for value, written in cart.measured(label):
        if (found := quantity.convert(value, written, "lb")) is not None:
            return found
    return quantity.convert(holds, unit, "lb") if holds else None


def read_size(item: Data, size: Data) -> None:
    """Work out how much a size holds in the ingredient's unit, and what one costs."""
    if size.get("by_hand"):
        size["estimated"] = False
    else:
        found, guessed = cart.holds(size["size"], item["unit"], item.get("package"), item.get("package_size") or 0, item["name"], size.get("product") or "")
        size["holds"], size["estimated"] = found or None, guessed
        if size["holds"]:
            size["holds"] = round(size["holds"], 4)
    price = size.get("price")
    if price is not None and size.get("by_weight"):
        pounds = _pounds(size["size"], size["holds"], item["unit"])
        price = price * pounds if pounds else None
    size["each"] = None if price is None else round(price, 2)


def _same_size(sizes: list[Data], brand: str, name: str, amount: float | None) -> list[Data]:
    """The entries for this product that hold the same: "5 lb" and "5 lbs" are one bag."""
    if not amount or not name:
        return []
    return [size for size in sizes if same(size["brand"], brand) and same(size["product"], name) and size.get("holds") and abs(size["holds"] / amount - 1) < 0.002]


def _merge_doubles(data: Data, item: Data) -> bool:
    """Put a product that is on file twice in the same size together, with the newest price."""
    approved = {product["id"] for approval in data.get("approvals", {}).values() for line in approval["list"]["buy"] for product in line.get("products") or []}
    sizes, merged = item.get("sizes") or [], False
    for size in list(sizes):
        if size not in sizes or size.get("gone"):
            continue
        twins = [twin for twin in _same_size(sizes, size["brand"], size["product"], size.get("holds")) if not twin.get("gone")]
        if len(twins) < 2 or sum(twin["id"] in approved for twin in twins) > 1:
            continue
        # An approved list points at its products, so that one keeps its place.
        keep = next((twin for twin in twins if twin["id"] in approved), twins[0])
        newest = max(twins, key=lambda twin: twin["at"])
        past = {entry["at"]: entry for twin in twins for entry in twin.get("history") or []}
        by_hand = any(twin.get("by_hand") for twin in twins)
        keep.update({key: value for key, value in newest.items() if key not in ("id", "size", "holds", "estimated")})
        keep["history"] = [past[day] for day in sorted(past)][-HISTORY_KEPT:]
        if by_hand:
            keep.update(by_hand=True, estimated=False)
        sizes[:] = [other for other in sizes if other is keep or not any(other is twin for twin in twins)]
        merged = True
    return merged


def catch_up(data: Data) -> bool:
    """Read the sizes on file that an earlier version couldn't. True when anything changed."""
    changed = False
    for item in data["ingredients"].values():
        for size in item.get("sizes") or []:
            if (brand := brand_name(size["brand"])) != size["brand"]:
                size["brand"] = brand
                changed = True
            if not size.get("holds") and not size.get("by_hand") and item.get("unit"):
                read_size(item, size)
                changed = changed or bool(size["holds"])
        changed = _merge_doubles(data, item) or changed
    return changed


def unread(data: Data, item: Data) -> list[Data]:
    """The sizes we'd buy if anyone knew how much is in them."""
    return [size for size in item.get("sizes") or [] if not size.get("holds") and not size.get("gone") and fits_brand(data, item, size["brand"])]


def choose(need: float, options: list[Data]) -> tuple[list[tuple[Data, int]], str | None]:
    """Which packages cover the need, as [(size, count)], and why when there was a choice.

    The cheapest that covers it, from one size or two together. When others cost about the
    same, the one that leaves the least. Without prices: the least left over, but never a
    pile of tiny packages.
    """
    if need <= 1e-9 or not options:
        return [], None
    priced = [size for size in options if size.get("each") is not None]
    pool = priced or options

    def count(amount: float, size: Data) -> int:
        return max(0, math.ceil(amount / size["holds"] - 1e-9))

    ways: list[list[tuple[Data, int]]] = []
    for at, first in enumerate(pool):
        most = count(need, first)
        ways.append([(first, most)])
        for other in pool[at + 1 :]:
            for some in range(1, min(most, MOST_OF_ONE)):
                if more := count(need - some * first["holds"], other):
                    ways.append([(first, some), (other, more)])

    def left(way: list[tuple[Data, int]]) -> float:
        return round(sum(size["holds"] * many for size, many in way) - need, 4)

    def many(way: list[tuple[Data, int]]) -> int:
        return sum(number for _, number in way)

    def cost(way: list[tuple[Data, int]]) -> float:
        return sum((size.get("each") or 0) * number for size, number in way)

    if priced:
        least = min(cost(way) for way in ways)
        best = min((way for way in ways if cost(way) <= least * (1 + CLOSE) + 1e-9), key=lambda way: (left(way), many(way), cost(way)))
    else:
        fewest = min(many(way) for way in ways)
        best = min((way for way in ways if many(way) <= fewest + 2), key=lambda way: (left(way), many(way)))
    why = None
    others = [way for way in ways if len(way) == 1 and (len(best) > 1 or way[0][0] is not best[0][0])]
    if priced and others:
        other = min(others, key=cost)
        said = f"{other[0][1]} × {other[0][0]['size']} (${cost(other):.2f})"
        why = f"Cheaper than {said}." if cost(other) > cost(best) + 0.005 else f"About the same price as {said}, with less left over."
    return best, why


def buy(data: Data, item: Data, need: float, on_hand: float | None) -> Data | None:
    """The packages for one line of the list. None when no size is known at all."""
    have = on_hand or 0
    missing = max(0.0, need - have)
    if options := on_sale_here(data, item):
        chosen, why = choose(missing, options)
        shown = chosen or [(min(options, key=lambda size: size["holds"]), 0)]
        total = sum(size["holds"] * count for size, count in chosen)
        packages = sum(count for _, count in chosen)
        return {
            "package": " + ".join(size["size"] for size, _ in shown), "package_size": round(total / packages, 4) if packages else shown[0][0]["holds"],
            "size_checked": not any(size.get("estimated") for size, _ in shown), "packages": packages, "left": round(have + total - need, 2),
            "brand": " or ".join(dict.fromkeys(size["brand"] for size, _ in shown)), "why": why,
            "products": [{**{key: size.get(key) for key in ("id", "brand", "product", "size", "holds")}, "count": count} for size, count in chosen],
        }  # fmt: skip
    size = item.get("package_size")
    if not size or size <= 0:
        return None
    # The tiny allowance keeps 3 × 0.1 from becoming one package too many.
    packages = math.ceil(missing / size - 1e-9)
    return {"package": item.get("package"), "package_size": size, "size_checked": bool(item.get("size_checked")), "packages": packages, "left": round(have + packages * size - need, 2)}


def cost_of(data: Data, item: Data, line: Data) -> tuple[float | None, str | None]:
    """What a line costs at the regular price, and the day of its oldest price."""
    if not line["packages"]:
        return 0.0, None
    if products := line.get("products"):
        known = {size["id"]: size for size in item.get("sizes") or []}
        now = [(known.get(product["id"]) or {}, product["count"]) for product in products]
        if any(size.get("each") is None for size, _ in now):
            return None, None
        return round(sum(size["each"] * count for size, count in now), 2), min(size["at"] for size, _ in now)
    if item.get("price") is not None:
        return round(item["price"] * line["packages"], 2), item.get("price_at")
    # Approved before anyone looked up prices: what the same amount costs now is the best there is.
    chosen, _ = choose(max(0.0, line["need"] - (line["on_hand"] or 0)), on_sale_here(data, item))
    if chosen and all(size.get("each") is not None for size, _ in chosen):
        return round(sum(size["each"] * count for size, count in chosen), 2), min(size["at"] for size, _ in chosen)
    return None, None


def is_stale(data: Data, day: str | None, today: str) -> bool:
    """Whether a price from that day has to be looked up again."""
    return not day or day <= (date.fromisoformat(today) - timedelta(days=setting(data, "stale_days"))).isoformat()


def money(data: Data, lines: list[Data], today: str) -> Data:
    """The total of a list, and how far to trust it."""
    unpriced = [line["name"] for line in lines if line["cost"] is None]
    dated = [(line["priced_at"], line["name"]) for line in lines if line["cost"] is not None]
    return {
        "total": round(sum(line["cost"] or 0 for line in lines), 2), "priced": len(dated), "unpriced": unpriced,
        "stale": [name for day, name in dated if is_stale(data, day, today)], "oldest": min((day for day, _ in dated if day), default=None),
    }  # fmt: skip


def unit_price(data: Data, item: Data, amount: float) -> float | None:
    """What one unit of an ingredient costs when about this much is bought."""
    options = [size for size in on_sale_here(data, item) if size.get("each") is not None]
    if options:
        chosen, _ = choose(amount, options)
        held = sum(size["holds"] * count for size, count in chosen)
        return sum(size["each"] * count for size, count in chosen) / held if held else None
    if item.get("price") is not None and item.get("package_size"):
        return item["price"] / item["package_size"]
    return None


# Research


def researched(item: Data) -> str | None:
    """The day someone last looked this ingredient's brand up."""
    return (item.get("research") or {}).get("at")


def record(data: Data, item: Data, products: list[Data], day: str, store: str | None, source: str) -> Data:
    """Put what the store's page said on file. Answers with what it came to, product by product."""
    sizes = item.setdefault("sizes", [])
    told: Data = {"saved": [], "moved": [], "unread": []}
    for given in products:
        brand, name, label = brand_name(given["brand"]), tidy(given.get("product")), tidy(given["size"])
        match = [size for size in sizes if same(size["brand"], brand) and same(size["size"], label)]
        known = next((size for size in match if same(size["product"], name)), None)
        if known is None and len(match) == 1 and (not name or source == "cart"):
            known = match[0]
        if known is None and name and not given.get("gone"):
            # The same product, sent again with a size that says more.
            again = [size for size in sizes if same(size["brand"], brand) and same(size["product"], name) and not size.get("holds")]
            if len(again) == 1:
                known = again[0]
                known["size"] = label
            elif not again:
                probe = {"size": label, "product": name}
                read_size(item, probe)
                alike = _same_size(sizes, brand, name, probe["holds"])
                known = next((size for size in alike if not size.get("gone")), alike[0] if alike else None)
        if given.get("gone"):
            if known:
                known.update(gone=True, at=day)
                told["saved"].append({"product": known["product"], "size": known["size"], "now": "marked as no longer sold"})
            continue
        if known and known["at"] > day:
            continue
        fresh = known or {"id": uuid.uuid4().hex, "brand": brand, "product": name or label, "size": label, "history": []}
        was = fresh.get("each")
        for key in ("price", "sale_price", "sale_ends", "coupon", "by_weight", "available", "note"):
            if key in given or source != "cart":
                fresh[key] = given.get(key)
        fresh.update(at=day, store=store, source=source, gone=False)
        read_size(item, fresh)
        if known is None:
            sizes.append(fresh)
        if fresh["each"] is not None:
            past = fresh["history"]
            if past and past[-1]["at"] == day:
                past[-1]["price"] = fresh["each"]
            else:
                past.append({"at": day, "price": fresh["each"]})
            del past[:-HISTORY_KEPT]
        row = {"product": fresh["product"], "size": label, "holds": fresh["holds"] and f"{'about ' if fresh['estimated'] else ''}{quantity.plain(fresh['holds'])} {item['unit']}", "one_costs": fresh["each"]}
        told["saved"].append(row)
        if fresh["holds"] is None:
            told["unread"].append(f"{fresh['product']}, “{label}” (counted in {item['unit']})")
        if was and fresh["each"] is not None and abs(fresh["each"] / was - 1) > MOVED:
            told["moved"].append(f"{fresh['product']} ({label}): ${was:.2f} → ${fresh['each']:.2f}")
    if source != "cart":
        item["research"] = {"at": day, "store": store, "found": bool(products)}
    return told


def brands(item: Data) -> list[Data]:
    """The brands on file for an ingredient, cheapest per unit first."""
    out: dict[str, Data] = {}
    for size in item.get("sizes") or []:
        if not size.get("gone") and size.get("available") is not False:
            entry = out.setdefault(size["brand"].lower(), {"brand": size["brand"], "sizes": [], "per_unit": None})
            entry["sizes"].append({key: size.get(key) for key in ("id", "product", "size", "holds", "each", "at")})
            if size.get("each") is not None and size.get("holds"):
                entry["per_unit"] = min(entry["per_unit"] or math.inf, size["each"] / size["holds"])
    return sorted(out.values(), key=lambda entry: (entry["per_unit"] is None, entry["per_unit"] or 0, entry["brand"].lower()))


def why_research(data: Data, item: Data, today: str) -> str | None:
    """Why the store has to be looked at for this ingredient, if it does."""
    if item.get("brand_to_choose"):
        named = [entry for entry in brands(item) if not same(entry["brand"], STORE_BRAND) and not same(entry["brand"], NO_BRAND)]
        fresh = named and not is_stale(data, max(size["at"] for entry in named for size in entry["sizes"]), today)
        return None if fresh else "brands wanted"
    looked = item.get("research") or {}
    if looked and not looked.get("found"):
        return "not found last time" if looked["at"] <= (date.fromisoformat(today) - timedelta(days=NOT_FOUND_DAYS)).isoformat() else None
    own = [size for size in item.get("sizes") or [] if fits_brand(data, item, size["brand"]) and not size.get("gone")]
    priced = [size["at"] for size in own if size.get("each") is not None]
    if not priced:
        if own:
            return "no price"
        return "new ingredient" if item.get("added") and not looked else "never researched"
    return "price is old" if is_stale(data, max(priced), today) else None


# Files an AI app kept before there were tools for this

YES = ("yes", "y", "true", "1")


def _money(text: str) -> float | None:
    found = re.search(r"\d+(?:\.\d+)?", (text or "").replace(",", ""))
    return float(found[0]) if found else None


def _day(text: str) -> str:
    return date.fromisoformat(tidy(text)[:10]).isoformat()


def read_files(text: str) -> tuple[str, list[Data], list[str]]:
    """Read meijer-research.csv or brand-choices.csv: which one it is, its rows, and the rows that make no sense."""
    rows = [[tidy(cell) for cell in row] for row in csv.reader(io.StringIO(text.lstrip("\ufeff"))) if any(cell.strip() for cell in row)]
    if rows and not re.match(r"\d{4}-", rows[0][0]):
        rows = rows[1:]
    kind = "brands" if rows and max(len(row) for row in rows) <= 5 else "research"
    out, bad = [], []
    for number, row in enumerate(rows, 1):
        try:
            if kind == "brands":
                day, ingredient, brand = _day(row[0]), row[1], row[2]
                if not ingredient or not brand:
                    raise ValueError
                out.append({"at": day, "ingredient": ingredient, "brand": brand, "by": row[3] if len(row) > 3 else ""})
                continue
            row = [*row, *[""] * (13 - len(row))]
            if not row[2] or not row[3] or not row[5]:
                raise ValueError
            available = row[11].lower()
            out.append({
                "at": _day(row[0]), "store": row[1], "ingredient": row[2], "brand": row[3], "product": row[4], "size": row[5], "price": _money(row[6]), "sale_price": _money(row[7]),
                "sale_ends": row[8] or None, "coupon": row[9].lower() in YES, "by_weight": row[10].lower() in YES, "available": available in YES if available else None, "note": row[12] or None,
            })  # fmt: skip
        except (ValueError, IndexError):
            bad.append(f"Row {number}: {', '.join(cell for cell in row if cell)[:80]}")
    return kind, sorted(out, key=lambda row: row["at"]), bad
