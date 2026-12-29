"""Sizes, brands and prices. Run with: python -m pytest tests"""

from datetime import date, timedelta

import pytest
from test_rules import WEEK, item, kitchen, meal, products, recipe, rules

TODAY = "2027-01-05"


def days_ago(days):
    return (date.fromisoformat(TODAY) - timedelta(days=days)).isoformat()


def sold(size, price=None, brand="Meijer", product=None, **extra):
    return {"brand": brand, "product": product or f"{brand} thing", "size": size, "price": price, **extra}


def shop(key="cheddar", *given, need=9, day=TODAY, **extra):
    """A week with one dinner that needs some of one thing, and what the store sells of it."""
    data = kitchen([item(key, **extra)], [recipe("a", 4, (key, need, ""))], [meal("m", "a")])
    if given:
        products.record(data, data["ingredients"][key], list(given), day, "Our store", "research")
    return data


def line(data):
    return rules.shopping_list(data, WEEK)["buy"][0]


def asked(data):
    return rules.asked(line(data))


# Reading sizes


@pytest.mark.parametrize(
    ("unit", "package", "holds", "label", "expected"),
    [
        ("oz", "8 oz block", 8, "2 lb", 32),
        ("oz", "8 oz", 8, "6 ct / 1 oz each", 6),
        ("oz", "8 oz", 8, "2 x 8 oz", 16),
        ("cup", "8 oz bag (2 cups)", 2, "32 oz", 8),
        ("count", "12 ct", 12, "18 ct", 18),
        ("count", "3 ct", 3, "each", 1),
        ("count", "3 lb bag", 6, "each", 1),
        ("count", "1 bunch (about 7)", 7, "each", 7),
        ("oz", "8 oz", 8, "each", None),
        ("lb", "about 2 lb pack", 2, "per lb", 1),
        ("lb", "about 2 lb pack", 2, "about 2.5 lb", 2.5),
        ("clove", "1 head (about 10 cloves)", 10, "3 oz sleeve", None),
    ],
)
def test_sizes_are_read_from_the_label(unit, package, holds, label, expected):
    thing = {**item("x", unit, holds), "package": package}
    size = {"size": label, "price": 3.0}
    products.read_size(thing, size)
    assert size["holds"] == expected


def test_something_sold_by_the_pound_costs_its_weight():
    thing = {**item("chicken", "lb", 2), "package": "about 2 lb pack"}
    size = {"size": "about 2.5 lb", "price": 2.99, "by_weight": True}
    products.read_size(thing, size)
    assert size["each"] == 7.48  # 2.5 × 2.99 is 7.475


def test_a_size_that_cant_be_read_is_kept_but_not_used():
    data = shop("cheddar", sold("family size", 4.0))
    told = data["ingredients"]["cheddar"]["sizes"]
    assert told[0]["holds"] is None and asked(data) == "2 × 8.0 oz"


# Choosing packages


def test_the_cheapest_packages_that_cover_it():
    data = shop("cheddar", sold("8 oz", 3.0), sold("16 oz", 5.0), sold("32 oz", 11.0))
    assert asked(data) == "1 × 16 oz" and line(data)["cost"] == 5.0 and "Cheaper than 2 × 8 oz ($6.00)" in line(data)["why"]


def test_about_the_same_price_buys_the_one_with_less_left_over():
    data = shop("cheddar", sold("10 oz", 5.1), sold("32 oz", 5.0))
    assert asked(data) == "1 × 10 oz" and "less left over" in line(data)["why"]


def test_two_sizes_can_go_together():
    data = shop("cheddar", sold("8 oz", 3.0), sold("16 oz", 5.0), need=24)
    assert asked(data) == "1 × 8 oz + 1 × 16 oz" and line(data)["cost"] == 8.0 and line(data)["packages"] == 2


def test_without_prices_the_least_is_left_over():
    assert asked(shop("cheddar", sold("5 oz"), sold("16 oz"))) == "2 × 5 oz"


def test_without_prices_nobody_buys_a_pile_of_tiny_packages():
    assert asked(shop("cheddar", sold("1 oz"), sold("16 oz"), need=16)) == "1 × 16 oz"


def test_gone_and_sold_out_sizes_are_left_out():
    data = shop("cheddar", sold("8 oz", 1.0, available=False), sold("16 oz", 5.0))
    assert asked(data) == "1 × 16 oz"
    products.record(data, data["ingredients"]["cheddar"], [{**sold("16 oz"), "gone": True}], TODAY, None, "research")
    assert asked(data) == "2 × 8.0 oz"  # back to the package it always expected


def test_what_is_on_hand_comes_off_first():
    data = shop("cheddar", sold("8 oz", 3.0), sold("16 oz", 5.0), on_hand=2)
    assert asked(data) == "1 × 8 oz"


# Brands


def test_a_brand_change_changes_which_sizes_are_used():
    data = shop("cheddar", sold("8 oz", 3.0), sold("10 oz", 6.0, brand="Tillamook"))
    assert asked(data) == "2 × 8 oz"
    data["ingredients"]["cheddar"]["brand"] = "tillamook"
    assert asked(data) == "1 × 10 oz" and line(data)["cost"] == 6.0


def test_the_kitchens_own_default_brand():
    data = shop("cheddar", sold("8 oz", 3.0), sold("10 oz", 6.0, brand="Tillamook"))
    data["settings"] = {"brand": "Tillamook"}
    assert asked(data) == "1 × 10 oz"


def test_brands_are_listed_cheapest_first():
    data = shop("cheddar", sold("8 oz", 6.0, brand="Dear"), sold("8 oz", 3.0, brand="Cheap"), sold("8 oz", brand="Unpriced"))
    assert [entry["brand"] for entry in products.brands(data["ingredients"]["cheddar"])] == ["Cheap", "Dear", "Unpriced"]


def test_a_size_someone_set_by_hand_wins():
    data = shop("cheddar", sold("16 oz", 5.0), pinned=True)
    assert asked(data) == "2 × 8.0 oz"


# Approvals


def approve(data, at="2027-01-05T12:00:00+00:00"):
    data["approvals"][WEEK] = {"by": "Alex", "at": at, "list": rules.shopping_list(data, WEEK)}


def test_research_leaves_an_approved_list_alone():
    data = shop()
    approve(data)
    products.record(data, data["ingredients"]["cheddar"], [sold("16 oz", 5.0)], TODAY, None, "research")
    now = rules.shopping_list(data, WEEK)
    assert rules.changes(data["approvals"][WEEK]["list"], now) == [] and now["fingerprint"] == data["approvals"][WEEK]["list"]["fingerprint"]
    assert now["buy"][0]["cost"] == 5.0  # but it does say what it will cost


def test_a_person_changing_the_size_reopens_it():
    data = shop()
    approve(data)
    data["ingredients"]["cheddar"].update(package="16 oz", package_size=16, edited_at="2027-01-05T13:00:00+00:00")
    assert rules.changes(data["approvals"][WEEK]["list"], rules.shopping_list(data, WEEK)) == ["Cheddar: 2 approved, now 1"]


def test_another_dinner_reopens_it():
    data = shop("cheddar", sold("8 oz", 3.0))
    approve(data)
    data["meals"]["n"] = meal("n", "a", day="Tue")
    assert rules.changes(data["approvals"][WEEK]["list"], rules.shopping_list(data, WEEK)) == ["Cheddar: 2 × 8 oz approved, now 3 × 8 oz"]


def test_a_list_approved_before_there_were_brands_still_stands():
    data = shop()
    approve(data)
    for key in ("cost", "priced_at"):
        data["approvals"][WEEK]["list"]["buy"][0].pop(key)
    products.record(data, data["ingredients"]["cheddar"], [sold("16 oz", 5.0)], TODAY, None, "research")
    assert rules.changes(data["approvals"][WEEK]["list"], rules.shopping_list(data, WEEK)) == []


# Prices and their age


@pytest.mark.parametrize(("age", "stale"), [(29, False), (30, True), (31, True)])
def test_a_price_lasts_thirty_days(age, stale):
    data = shop("cheddar", sold("8 oz", 3.0), day=days_ago(age))
    money = products.money(data, rules.shopping_list(data, WEEK)["buy"], TODAY)
    assert (money["stale"] == ["Cheddar"]) is stale
    assert (products.why_research(data, data["ingredients"]["cheddar"], TODAY) == "price is old") is stale


def test_a_total_says_what_it_leaves_out():
    data = kitchen(
        [item("cheddar"), item("beans", "count", 1.0)], [recipe("a", 4, ("cheddar", 9, ""), ("beans", 2, ""))], [meal("m", "a")]
    )
    products.record(data, data["ingredients"]["cheddar"], [sold("8 oz", 3.0)], days_ago(40), None, "research")
    money = products.money(data, rules.shopping_list(data, WEEK)["buy"], TODAY)
    assert (money["total"], money["unpriced"], money["stale"], money["oldest"]) == (6.0, ["Beans"], ["Cheddar"], days_ago(40))


def test_history_and_big_moves():
    data = shop("cheddar", sold("8 oz", 3.0), day=days_ago(31))
    told = products.record(data, data["ingredients"]["cheddar"], [sold("8 oz", 4.0)], TODAY, None, "research")
    size = data["ingredients"]["cheddar"]["sizes"][0]
    assert told["moved"] == ["Meijer thing (8 oz): $3.00 → $4.00"]
    assert [entry["price"] for entry in size["history"]] == [3.0, 4.0]


def test_an_older_row_never_overwrites_a_newer_price():
    data = shop("cheddar", sold("8 oz", 3.0))
    products.record(data, data["ingredients"]["cheddar"], [sold("8 oz", 9.0)], days_ago(5), None, "research")
    assert data["ingredients"]["cheddar"]["sizes"][0]["price"] == 3.0


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({}, "never researched"),
        ({"added": TODAY}, "new ingredient"),
        ({"added": TODAY, "research": {"at": days_ago(5), "found": False}}, None),
        ({"research": {"at": days_ago(5), "found": False}}, None),
        ({"research": {"at": days_ago(91), "found": False}}, "not found last time"),
        ({"brand_to_choose": True}, "brands wanted"),
    ],
)
def test_what_has_to_be_researched(change, why):
    data = shop()
    data["ingredients"]["cheddar"].update(change)
    assert products.why_research(data, data["ingredients"]["cheddar"], TODAY) == why


def test_brands_that_were_found_wait_for_the_family():
    data = shop("cheddar", sold("8 oz", 6.0, brand="Tillamook"))
    data["ingredients"]["cheddar"]["brand_to_choose"] = True
    assert products.why_research(data, data["ingredients"]["cheddar"], TODAY) is None


# Duet's files


def test_reading_the_research_file():
    text = "date researched,store,ingredient,brand,product,size as printed,regular price,sale price,sale ends,needs coupon,sold by weight,available,note\n" \
           '2026-12-29,Our store,Cheddar,Meijer,"Meijer Cheddar, Sharp",8 oz,$2.49,,,no,no,yes,\n2026-12-29,Our store,,Meijer,x,8 oz,1,,,,,,\n'
    kind, rows, bad = products.read_files(text)
    assert kind == "research" and len(rows) == 1 and len(bad) == 1
    assert (rows[0]["product"], rows[0]["price"], rows[0]["available"], rows[0]["at"]) == ("Meijer Cheddar, Sharp", 2.49, True, "2026-12-29")


def test_reading_the_brand_file():
    kind, rows, bad = products.read_files("date,ingredient,brand chosen,who chose it\n2026-12-30,Butter,Kerrygold,Alex\n")
    assert (kind, bad, rows) == ("brands", [], [{"at": "2026-12-30", "ingredient": "Butter", "brand": "Kerrygold", "by": "Alex"}])
