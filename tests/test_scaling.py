"""Half and double recipes, cooking times and what a recipe costs."""

import pytest
from test_products import TODAY, sold
from test_rules import WEEK, item, kitchen, meal, products, quantity, recipe, rules


@pytest.mark.parametrize(
    ("text", "by", "expected"),
    [
        ("1 1/2 cups shredded cheddar (about 6 ounces)", 2, "3 cups shredded cheddar (about 12 ounces)"),
        ("2 (8 oz) blocks cream cheese", 0.5, "1 (8 oz) blocks cream cheese"),
        ("1½ lb salmon, cut into 4 slices", 2, "3 lb salmon, cut into 4 slices"),
        ("2 tbsp plus 1 tsp soy sauce", 0.5, "1 tbsp plus ½ tsp soy sauce"),
        ("4 steaks, 1 inch thick", 0.5, "2 steaks, 1 inch thick"),
        ("3-4 garlic cloves, minced", 2, "6-8 garlic cloves, minced"),
        ("1/4 cup parmesan", 0.5, "⅛ cup parmesan"),
        ("1 cup milk", 1.25, "1¼ cup milk"),
        ("One 28 oz can tomatoes", 2, "2 28 oz can tomatoes"),
        ("about 2 cups broth", 2, "about 4 cups broth"),
        ("6 oz (170 g) chicken breast", 2.5, "15 oz (425 g) chicken breast"),
        ("Salt to taste", 2, None),
        ("# For the sauce", 2, None),
    ],
)
def test_rescale(text, by, expected):
    assert quantity.rescale(text, by) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("15 min", 15), ("45 minutes", 45), ("1 hr (20 min prep, 30 min cook)", 60), ("About 1 hour 10 minutes (25 min prep, 45 min cook)", 70), ("8 hr slow cooker", 480),
        ("30 min (10 min prep, 20 min cook, plus 30 min simmer)", 60), ("About 5 hr 25 min (40 min prep, 45 min bake, at least 4 hr to set)", 325), ("About 2.5 hours (mostly oven time)", 150),
        ("1½ hours", 90), ("30-40 min", 30), ("Not listed", None), (None, None),
    ],
)  # fmt: skip
def test_minutes(text, expected):
    assert quantity.minutes(text) == expected


def priced():
    data = kitchen(
        [item("beef", "lb", 1.0, category="Meat"), item("rice", "cup", 2.0), item("salt", "tsp", 50, staple=True), item("venison", "lb", 1.0, category="Meat", staple=True, have_it=True)],
        [recipe("bowl", 4, ("beef", 2, ""), ("rice", 1, ""), ("salt", 1, "")), recipe("roast", 6, ("venison", 3, ""))], [meal("m", "bowl"), meal("r", "roast", day="Tue")],
    )  # fmt: skip
    products.record(data, data["ingredients"]["beef"], [sold("1 lb", 5.0)], TODAY, None, "research")
    return data


def test_a_recipe_costs_what_it_uses():
    data = priced()
    assert rules.recipe_cost(data, data["recipes"]["bowl"]) == {"total": 10.0, "unpriced": ["Rice"], "known": False}
    assert rules.recipe_cost(data, data["recipes"]["bowl"], 0.5)["total"] == 5.0


def test_nothing_priced_costs_nothing_known():
    assert rules.recipe_cost(priced(), priced()["recipes"]["roast"]) is None


def test_trying_a_change_leaves_the_real_dinners_alone():
    data = priced()
    trial = rules.with_changes(data, lambda copy: copy["meals"]["m"].update(servings=2))
    assert (rules.list_total(data, WEEK), rules.list_total(trial, WEEK), data["meals"]["m"]["servings"]) == (10.0, 5.0, None)


def test_only_freezer_meat_has_to_thaw():
    data = priced()
    assert rules.thaw(data, data["meals"]["m"]) == []
    assert rules.thaw(data, data["meals"]["r"]) == [{"name": "Venison", "amount": 3, "unit": "lb"}]


@pytest.mark.parametrize(
    ("serves", "batch", "expected"),
    [
        (8, None, [("Half", 4), ("Whole", 8), ("Double", 16)]),
        (4, None, [("Whole", 4), ("Double", 8)]),
        (1, None, [("Enough for us", 2.5), ("Double", 5)]),
        (8, "Scale to us", [("Enough for us", 2.5), ("Half", 4), ("Whole", 8), ("Double", 16)]),
    ],
)
def test_how_much_there_is_to_choose_from(serves, batch, expected):
    assert [(choice["name"], choice["makes"]) for choice in rules.batch_choices({"servings": serves, "batch": batch}, 2.5)] == expected
