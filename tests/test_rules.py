"""The shopping rules. Run with: python -m pytest tests/test_rules.py"""

import importlib
from pathlib import Path
import sys
import types

import pytest

_pkg = types.ModuleType("fk")
_pkg.__path__ = [str(Path(__file__).parent.parent / "custom_components" / "family_kitchen")]
sys.modules["fk"] = _pkg
rules = importlib.import_module("fk.rules")
quantity = importlib.import_module("fk.quantity")
products = importlib.import_module("fk.products")

WEEK = "2026-12-21"


def item(key, unit="oz", size=8.0, **extra):
    return {"id": key, "name": key.title(), "category": "Produce", "unit": unit, "package": f"{size} {unit}", "package_size": size, "on_hand": None, "have_it": False, "staple": False, **extra}


def recipe(key, servings, *lines, **extra):
    return {"id": key, "name": key, "servings": servings, "batch": None, "effort": "Low", "lines": [{"ingredient": i, "qty": q, "as_written": w} for i, q, w in lines], **extra}


def meal(key, rec, slot="Confirmed", day="Mon", week=WEEK, **extra):
    return {"id": key, "week": week, "day": day, "slot": slot, "type": "Cook", "title": key, "recipe": rec, "servings": None, "already_bought": False, "cooked": False, **extra}


def kitchen(ingredients, recipes, meals):
    return {"ingredients": {x["id"]: x for x in ingredients}, "recipes": {x["id"]: x for x in recipes}, "meals": {x["id"]: x for x in meals}, "approvals": {}, "shopping_week": WEEK}


def buy(data, week=WEEK):
    return {line["ingredient"]: line["packages"] for line in rules.shopping_list(data, week)["buy"]}


@pytest.mark.parametrize(
    ("servings", "batch", "override", "expected"),
    [(6, None, None, 6), (1, None, None, 2.5), (6, "Scale to us", None, 2.5), (6, "Whole recipe", None, 6), (6, "Scale to us", 4, 4), (None, None, None, None), (None, None, 4, 4)],
)
def test_servings(servings, batch, override, expected):
    assert rules.servings_to_make({"servings": override}, {"servings": servings, "batch": batch}) == expected


def test_two_dinners_share_a_package():
    data = kitchen([item("spinach", size=5)], [recipe("a", 4, ("spinach", 2, "")), recipe("b", 4, ("spinach", 3, ""))], [meal("m1", "a"), meal("m2", "b", day="Tue")])
    assert buy(data) == {"spinach": 1}


def test_one_serving_recipe_is_scaled_up():
    data = kitchen([item("noodles")], [recipe("a", 1, ("noodles", 2.6, ""))], [meal("m", "a")])
    line = rules.shopping_list(data, WEEK)["buy"][0]
    assert (line["need"], line["packages"], line["left"]) == (6.5, 1, 1.5)


def test_on_hand_is_taken_off_before_rounding():
    data = kitchen([item("chicken", "lb", 2, on_hand=2.5)], [recipe("a", 4, ("chicken", 5.09, ""))], [meal("m", "a")])
    assert buy(data) == {"chicken": 2}


@pytest.mark.parametrize(("need", "size", "expected"), [(0.1 * 3, 0.3, 1), (8, 8, 1), (8.01, 8, 2), (0, 8, 0), (1.1 * 3, 1.1, 3)])
def test_rounding(need, size, expected):
    assert products.buy({}, {"unit": "oz", "package": "x", "package_size": size}, need, None)["packages"] == expected


def test_what_is_never_bought():
    data = kitchen(
        [item("x"), item("salt", have_it=True, staple=True)],
        [recipe("a", 4, ("x", 8, "")), recipe("s", 4, ("salt", 1, ""))],
        [
            meal("option", "a", slot="Low"),
            meal("bought", "a", already_bought=True),
            meal("other week", "a", week="2026-12-14"),
            meal("left", None, type="Leftovers"),
            meal("salty", "s"),
        ],
    )
    result = rules.shopping_list(data, WEEK)
    assert result["buy"] == [] and result["problems"] == []
    assert [line["ingredient"] for line in result["have"]] == ["salt"]


def test_carry_over_stays_on_its_own_week_only():
    data = kitchen([item("x", on_hand=3), item("salt", have_it=False, staple=True)], [recipe("a", 4, ("x", 8, ""))], [meal("m", "a", slot="Carry over")])
    before = buy(data)
    assert before == {"x": 1}
    assert rules.start_week(data, "2026-12-28", iter(["new"]).__next__) == ["m"]
    assert data["meals"]["new"]["slot"] == "Confirmed" and data["meals"]["new"]["already_bought"]
    assert buy(data, "2026-12-28") == {}
    # Last week's leftover count must not shrink next week's list.
    assert data["ingredients"]["x"]["on_hand"] is None and data["ingredients"]["salt"]["have_it"]
    with pytest.raises(ValueError):
        rules.start_week(data, "2026-12-28", iter(["again"]).__next__)


@pytest.mark.parametrize(
    ("rec", "kind"),
    [
        (None, "no_recipe"),
        (recipe("a", None, ("x", 1, "")), "no_servings"),
        (recipe("a", 4), "no_lines"),
        (recipe("a", 4, (None, 1, "a thing")), "no_ingredient"),
        (recipe("a", 4, ("x", None, "some x")), "no_amount"),
        (recipe("a", 4, ("nosize", 1, "")), "no_size"),
    ],
)
def test_problems(rec, kind):
    data = kitchen([item("x"), item("nosize", size=None)], [rec] if rec else [], [meal("m", "a" if rec else None)])
    assert [problem["kind"] for problem in rules.shopping_list(data, WEEK)["problems"]] == [kind]


def test_to_taste_only_passes_for_a_staple_in_the_house():
    data = kitchen([item("salt", have_it=True, staple=True)], [recipe("a", 4, ("salt", None, "salt to taste"))], [meal("m", "a")])
    assert rules.shopping_list(data, WEEK)["problems"] == []
    data["ingredients"]["salt"]["have_it"] = False
    assert rules.shopping_list(data, WEEK)["problems"]


def test_picking_swaps_the_option_but_keeps_added_dishes():
    data = kitchen([], [recipe("a", 4), recipe("b", 4, effort="High")], [meal("one", "b"), meal("side", "a", added=True), meal("two", "a", slot="Low"), meal("tue", "a", day="Tue")])
    rules.confirm(data, "two")
    assert {key: m["slot"] for key, m in data["meals"].items()} == {"one": "High", "side": "Confirmed", "two": "Confirmed", "tue": "Confirmed"}


def test_changes_after_approval():
    data = kitchen([item("x"), item("y")], [recipe("a", 4, ("x", 8, "")), recipe("b", 4, ("x", 8, ""), ("y", 1, ""))], [meal("m", "a"), meal("n", "b", slot="Low", day="Tue")])
    approved = rules.shopping_list(data, WEEK)
    assert rules.changes(approved, approved) == []
    data["meals"]["n"]["slot"] = "Confirmed"
    now = rules.shopping_list(data, WEEK)
    assert now["fingerprint"] != approved["fingerprint"]
    assert rules.changes(approved, now) == ["X: 1 approved, now 2", "Y was added (1)"]


@pytest.mark.parametrize(
    ("text", "qty", "unit", "ok"),
    [
        ("2 3/4 cups broth", 2.75, "cup", True),
        ("1½ lb (680 g) chicken", 1.5, "lb", True),
        ("6 oz (170 g) chicken breast", 0.375, "lb", True),
        ("6 oz (170 g) chicken breast", 6, "lb", False),
        ("2 tsp + 1/2 tsp garlic powder", 2.5, "tsp", True),
        ("Three 8 oz blocks cream cheese", 24, "oz", True),
        ("Three 8 oz blocks cream cheese", 8, "oz", False),
        ("2 cans (15 oz) diced tomatoes", 29, "oz", True),
        ("2 cans (15 oz) diced tomatoes", 15, "oz", False),
        ("Four 14.5-ounce cans tomatoes", 58, "oz", True),
        ("One 9-ounce package tortellini", 9, "oz", True),
        ("1 can (16 oz) kidney beans", 16, "oz", True),
        ("4 rib eye steaks (8 ounces each)", 0.5, "lb", False),
        ("3 large breasts, about 1 3/4 to 2 lb", 1.9, "lb", True),
        ("2 1/2 lb venison loin", 2.5, "lb", True),
        ("4 rib eye steaks (8 ounces each)", 2, "lb", True),
        ("2 tbsp honey", 6, "tsp", True),
        ("2 tbsp honey", 2, "tsp", False),
        ("1.5 to 2 lb venison roast", 1.75, "lb", True),
        ("3 tablespoons butter, plus more for the dish", 4, "tbsp", True),
        ("3 tablespoons butter, plus more for the dish", 2, "tbsp", False),
        ("6 oz (170 g) jumbo shells (18–20)", 6, "oz", True),
        ("1 cup parmesan", 3, "oz", True),
        ("salt to taste", 1, "tsp", True),
    ],
)
def test_wording(text, qty, unit, ok):
    assert (quantity.check_wording(text, qty, unit) is None) == ok


def test_odd_one_out_between_recipes():
    rows = [("a", 3, "1 cup parmesan", "p"), ("b", 1.5, "1/2 cup parmesan", "p"), ("c", 9, "1 cup parmesan", "p"), ("d", 0.8, "1/4 cup", "p")]
    assert set(quantity.volume_ratios(rows)) == {"c"}


def test_missing_ingredients():
    written = ["# Sauce", "1 tsp dried dill", "2 cups chicken stock", "1/2 tsp salt", "Parsley, for serving", "1 tomato", "1/3 cup half & half", "Raisins (optional)"]
    lines = ["2 cup chicken broth Chicken broth, low-sodium", "1 tomatoes Tomatoes", "1/3 cup half & half Half and half"]
    assert quantity.unlisted(written, lines) == ["1 tsp dried dill"]
    assert quantity.unlisted(written, []) == ["1 tsp dried dill", "2 cups chicken stock", "1 tomato", "1/3 cup half & half"]


def test_suggestions():
    items = [item("fresh dill", "tbsp"), item("maple syrup", "tbsp"), item("orange", "count")]
    dill = quantity.suggest("1 tsp dried dill", items)
    assert (dill["ingredient"], dill["name"], dill["qty"], dill["unit"]) == (None, "Dried dill", 1, "tsp")
    assert quantity.suggest("1 tbsp maple syrup", items)["ingredient"] == "maple syrup"
    assert quantity.suggest("½ tsp maple syrup", items)["qty"] == 0.167
    assert quantity.suggest("Graham Cracker Crust (book p.25)", items)["qty"] is None


def test_dinners_for_the_calendar():
    recipes = [recipe("Ziti", 8, total_time="45 minutes"), recipe("Salad", 3.5)]
    meals = [
        meal("Ziti (new, To try)", "Ziti", day="Sun"),
        meal("option", "Salad", slot="Low", day="Mon"),
        meal("moving", "Salad", slot="Carry over", day="Tue"),
        meal("Leftovers", None, day="Wed", type="Leftovers"),
        meal("old", "Ziti", week="2026-12-14"),
        meal("next", "Salad", week="2026-12-28", day="Fri"),
    ]
    data = kitchen([], recipes, meals)
    days = rules.dinners_by_day(data, WEEK)
    assert days == {
        "2026-12-27": {"title": "Ziti", "servings": 8, "about": "45 minutes"},
        "2026-12-23": {"title": "Leftovers", "servings": None, "about": ""},
        "2027-01-01": {"title": "Salad", "servings": None, "about": ""},
    }
    data["meals"]["side"] = meal("side", "Salad", day="Sun", added=True)
    assert rules.dinners_by_day(data, WEEK)["2026-12-27"]["title"] in ("Ziti + Salad", "Salad + Ziti")


# The store cart

cart = importlib.import_module("fk.cart")


@pytest.mark.parametrize(
    ("label", "unit", "usual", "usual_holds", "expected"),
    [
        ("12 oz", "cup", "16 oz box (about 2.5 cups)", 2.5, 1.875),  # by comparing with the usual package
        ("32 fl oz", "cup", "32 oz bottle (4 cups)", 4, 4),
        ("32 fl oz", "oz", "32 oz carton", 32, 32),
        ("4 pack, 4 oz each", "oz", "16 oz", 16, 16),
        ("4 x 4 oz", "oz", "8 oz", 8, 16),
        ("1 dozen", "count", "12 ct", 12, 12),
        ("half gallon", "cup", "64 oz bottle", 8, 8),
        ("each", "clove", "1 head (about 10 cloves)", 10, 10),
        ("8 oz", "count", "8 oz tub (2 balls)", 2, 2),
        ("per lb", "lb", "1 lb pack", 1, 1),
        ("Family size", "oz", "8 oz bag", 8, None),  # never a guess
        ("each", "oz", "8 oz bag", 8, None),
    ],
)
def test_package_label(label, unit, usual, usual_holds, expected):
    found = cart.package_holds(label, unit, usual, usual_holds)
    assert found is None if expected is None else found == pytest.approx(expected, rel=0.02)


def wanted(name="Spinach", need=7.0, packages=2, size=5.0, unit="oz", package="5 oz bag", on_hand=None):
    return {"ingredient": name.lower(), "name": name, "need": need, "packages": packages, "package_size": size, "package": package, "unit": unit, "on_hand": on_hand}


def put(count, size="5 oz", item="Spinach", **extra):
    return {"item": item, "product": f"Meijer {item}", "size": size, "count": count, **extra}


@pytest.mark.parametrize(
    ("products", "status"),
    [
        ([put(2)], "ok"),
        ([put(1)], "short"),
        ([put(3)], "over"),
        ([put(0)], "missing"),
        ([], "missing"),
        ([put(1, "10 oz")], "ok"),  # one bigger bag does it
        ([put(2, "10 oz")], "over"),
        ([put(1, "6 oz"), put(1, "5 oz")], "ok"),
        ([put(1, "16 oz"), put(1, "5 oz")], "over"),
        ([put(1, "5 lb")], "over"),  # a pound where an ounce was meant
        ([put(2, "Large bag")], "size"),
        ([put(2, substitute=True)], "swap"),
        ([put(1, substitute=True)], "short"),  # a substitute still has to be enough
    ],
)
def test_cart_line(products, status):
    assert cart.check({"buy": [wanted()]}, products)["lines"][0]["status"] == status


def test_cart_counts_what_is_in_the_house_and_names_extras():
    out = cart.check({"buy": [wanted(on_hand=3)]}, [put(1), put(1, "12 oz", item="Cookies")])
    assert out["lines"][0]["status"] == "ok"
    assert [x["name"] for x in out["extras"]] == ["Cookies"]


def test_cart_offers_the_real_package_size():
    line = cart.check({"buy": [wanted()]}, [put(2, "6 oz")])["lines"][0]
    assert (line["status"], line["learn"]) == ("ok", {"package": "6 oz", "package_size": 6})
    assert cart.check({"buy": [wanted()]}, [put(2)])["lines"][0]["learn"] is None


@pytest.mark.parametrize(
    ("text", "unit", "expected"),
    [("2 cups flour", "cup", 2), ("1 lb beef", "oz", 16), ("3 tsp salt", "tbsp", 1), ("2 eggs", "count", 2), ("2 cans beans", "oz", None), ("1 cup flour", "oz", None), ("2 cans (15 oz) beans", "oz", None), ("1 to 2 tbsp oil", "tbsp", 2), ("2 garlic cloves, minced", "clove", 2), ("2 heads garlic", "clove", None), ("2 dozen eggs", "count", None)],
)
def test_amount_from_wording(text, unit, expected):
    assert quantity.from_wording(text, unit) == expected


@pytest.mark.parametrize(("approved", "in_the_house"), [(False, False), (True, True)])
def test_a_new_staple_is_bought_before_it_is_assumed(approved, in_the_house):
    data = kitchen([item("zaatar", "tsp", 20, staple=True, first_time=True), item("oil", staple=True)], [recipe("a", 4, ("zaatar", 2, "2 tsp zaatar"))], [meal("m", "a")])
    if approved:
        data["approvals"][WEEK] = {"list": rules.shopping_list(data, WEEK)}
    rules.start_week(data, rules.next_week(WEEK), lambda: "x")
    assert data["ingredients"]["zaatar"]["have_it"] is in_the_house
    assert data["ingredients"]["oil"]["have_it"] is True


# Either/or ingredients


def meatloaf(*picks, **more):
    lines = [
        {"ingredient": "beef", "qty": 2, "as_written": "2 lb ground beef", "choice": "Meat: Beef", "usual": True},
        {"ingredient": "venison", "qty": 2, "as_written": "2 lb ground venison", "choice": "Meat: Venison", "usual": False},
        {"ingredient": "sausage", "qty": 1, "as_written": "1 lb sausage", "choice": "Meat: Italian sausage", "usual": False},
        {"ingredient": "beans", "qty": 16, "as_written": "16 oz dried beans", "choice": "Beans: Homemade", "usual": False},
        {"ingredient": "cumin", "qty": 1, "as_written": "1 tsp cumin", "choice": "Beans: Homemade", "usual": False},
        {"ingredient": "canned", "qty": 1, "as_written": "1 can beans", "choice": "Beans: Canned", "usual": True},
        {"ingredient": "onion", "qty": 1, "as_written": "1 onion"},
    ]
    loaf = {**recipe("loaf", 4), "lines": lines, **more}
    items = [item(name, "lb") for name in ("beef", "venison", "sausage")] + [item(name) for name in ("beans", "cumin", "canned", "onion")]
    return kitchen(items, [loaf], [{**meal("m", "loaf"), "picks": list(picks)}])


def bought(data):
    result = rules.shopping_list(data, WEEK)
    return {line["ingredient"]: line["need"] for line in result["buy"] + result["have"]}, result["problems"]


@pytest.mark.parametrize(
    ("picks", "expected"),
    [
        ((), {"beef": 2, "canned": 1, "onion": 1}),
        (("Meat: Venison",), {"venison": 2, "canned": 1, "onion": 1}),
        (("Meat: Beef", "Meat: Venison"), {"beef": 1, "venison": 1, "canned": 1, "onion": 1}),
        (("Beans: Homemade",), {"beef": 2, "beans": 16, "cumin": 1, "onion": 1}),
        (("Beans: Homemade", "Beans: Canned"), {"beef": 2, "beans": 8, "cumin": 0.5, "canned": 0.5, "onion": 1}),
        (("Greens: Kale", "Meat: Lamb"), {"beef": 2, "canned": 1, "onion": 1}),  # not offered here
    ],
)
def test_choices_decide_what_is_bought(picks, expected):
    assert bought(meatloaf(*picks)) == (expected, [])


def notion(lines, picks):
    """Notion's own formula, line by line, to compare with."""
    out = {}
    offered = {line["choice"] for line in lines if line.get("choice")}
    for line in lines:
        share = 1
        if choice := line.get("choice"):
            hits = [other for other in offered if other.split(":")[0] == choice.split(":")[0] and other in picks]
            share = (1 if line["usual"] else 0) if not hits else 1 / len(hits) if choice in hits else 0
        if share:
            out[line["ingredient"]] = round(line["qty"] * share, 2)
    return out


def test_choices_match_notion_for_every_combination():
    every = ("Meat: Beef", "Meat: Venison", "Meat: Italian sausage", "Beans: Homemade", "Beans: Canned")
    for bits in range(2 ** len(every)):
        picks = [pick for index, pick in enumerate(every) if bits >> index & 1]
        data = meatloaf(*picks)
        assert bought(data)[0] == notion(data["recipes"]["loaf"]["lines"], picks), picks


def test_a_choice_nobody_made_blocks_the_list():
    data = meatloaf()
    for line in data["recipes"]["loaf"]["lines"]:
        line["usual"] = False
    problems = bought(data)[1]
    assert [problem["kind"] for problem in problems] == ["no_choice", "no_choice"]
    assert "Beef or Venison or Italian sausage" in problems[0]["text"]
    data["meals"]["m"]["picks"] = ["Meat: Venison", "Beans: Canned"]
    assert bought(data) == ({"venison": 2, "canned": 1, "onion": 1}, [])


def test_a_different_pick_changes_an_approved_list():
    data = meatloaf()
    approved = rules.shopping_list(data, WEEK)
    data["meals"]["m"]["picks"] = ["Meat: Venison"]
    assert rules.changes(approved, rules.shopping_list(data, WEEK)) == ["Beef is no longer needed", "Venison was added (1)"]


def test_tidy_choices():
    data = meatloaf()
    loaf = data["recipes"]["loaf"]
    loaf["lines"][1]["usual"] = True  # two usual ones would buy both
    del loaf["lines"][5]  # and one version left isn't a choice
    rules.tidy_choices(loaf)
    assert [line.get("usual") for line in loaf["lines"]] == [True, False, False, None, None, None]
    assert bought(data)[0] == {"beef": 2, "beans": 16, "cumin": 1, "onion": 1}


# Shopping outside the plan


def test_the_extra_list_keeps_to_itself():
    data = kitchen(
        [item("ham", "lb", 5), item("oil", staple=True, have_it=False), item("sugar", staple=True, have_it=True, first_time=True), item("salt", staple=True, have_it=True)],
        [recipe("party", 8, ("ham", 8, ""), ("oil", 1, ""), ("sugar", 2, ""), ("salt", 1, "")), recipe("a", 4, ("ham", 2, ""))],
        [meal("m", "a")],
    )
    data["extra"] = {"recipes": [], "house": {}, "past": []}
    week = rules.shopping_list(data, WEEK)
    assert rules.shopping_list(data, rules.EXTRA)["buy"] == []
    data["extra"]["recipes"].append({"id": "x", "recipe": "party", "servings": None, "picks": []})
    # Staples start ticked whatever the week says, except one that was never bought.
    assert buy(data, rules.EXTRA) == {"ham": 2, "sugar": 1}
    data["extra"]["recipes"][0]["servings"] = 4
    data["extra"]["house"] = {"ham": {"on_hand": 1}, "salt": {"have_it": False}, "sugar": {"have_it": True}}
    assert buy(data, rules.EXTRA) == {"ham": 1, "salt": 1}
    # The week's list never moved, and the family calendar knows nothing about it.
    assert rules.shopping_list(data, WEEK) == week
    assert list(rules.dinners_by_day(data, WEEK)) == [WEEK]


def test_the_extra_list_follows_choices():
    data = meatloaf()
    data["extra"] = {"recipes": [{"id": "x", "recipe": "loaf", "servings": 8, "picks": ["Meat: Beef", "Meat: Venison"]}], "house": {}, "past": []}
    need = {line["ingredient"]: line["need"] for line in rules.shopping_list(data, rules.EXTRA)["buy"]}
    assert need == {"beef": 2, "venison": 2, "canned": 2, "onion": 2}


@pytest.mark.parametrize(
    ("was", "text", "times"),
    [
        ("2 cups spinach", "4 cups baby spinach", 2),
        ("1 1/2 lbs salmon, cut into 4 slices", "3 lb salmon", 2),
        ("1 (8-ounce) block cream cheese", "2 (8-ounce) blocks cream cheese", 2),
        ("1 cup milk", "8 tbsp milk", 0.5),
        ("3 garlic cloves, minced", "3 garlic cloves, sliced", 1),
        ("1 can beans", "1 cup beans", None),
        ("1 can beans", "2 cups beans", None),
        ("1 cup plus 2 tbsp flour", "2 cups flour", None),
        ("salt to taste", "1 tsp salt", None),
    ],
)
def test_new_wording_scales_the_amount_only_when_it_is_sure(was, text, times):
    assert quantity.scale(was, text) == (times if times is None else pytest.approx(times))


def test_rows_put_each_shopping_line_with_its_wording():
    items = {key: {**item(key), "name": name} for key, name in [("s", "Sugar"), ("p", "Powdered sugar"), ("b", "Butter"), ("r", "Rotini"), ("v", "Venison, ground"), ("g", "Ground beef")]}
    made = recipe("cake", 4, ("s", 1.5, "1½ cups sugar"), ("p", 0.75, "¾ cup powdered sugar"), ("b", 3, "2 tbsp butter, plus more for the pan"), ("r", 14, "4 cups spiral noodles"), ("g", 1, "1 lb beef"), ("v", 1, "1 lb beef (venison instead)"))
    made["lines"][4].update(choice="Meat: Beef", usual=True)
    made["lines"][5].update(choice="Meat: Venison", usual=False)
    made["written"] = ["# Cake", "1½ cups sugar", "2 tbsp butter", "Butter for the pan", "4 cups spiral noodles", "1 lb beef"]
    found = rules.rows({"ingredients": items}, made)
    assert [row["lines"] for row in found["rows"]] == [[], [0], [2], [2], [3], [4, 5]]
    assert found["loose"] == [1], "powdered sugar must not follow a change to the sugar"


def test_a_question_about_an_amount_is_shown_until_it_is_settled():
    data = {"ingredients": {"a": item("a")}, "recipes": {"r": recipe("r", 2, ("a", 4, "4 oz a"))}}
    data["recipes"]["r"]["lines"][0]["ask"] = "The recipe now says 8 oz."
    assert rules.amount_warnings(data)["r"][0]["text"] == "The recipe now says 8 oz."
    data["recipes"]["r"]["lines"][0]["checked"] = True
    assert not rules.amount_warnings(data)


# Dragging dinners


def week_of(*meals, recipes=()):
    return {"meals": {m["id"]: m for m in meals}, "recipes": {r["id"]: r for r in recipes}}


def test_an_idea_dropped_on_another_day_becomes_its_dinner():
    data = week_of(meal("soup", "soup", "Low", "Mon"), meal("tacos", "tacos", "Confirmed", "Thu"), recipes=[recipe("tacos", 4)])
    moved = rules.place(data, "soup", "Thu")
    assert (data["meals"]["soup"]["day"], data["meals"]["soup"]["slot"]) == ("Thu", "Confirmed")
    assert (data["meals"]["tacos"]["day"], data["meals"]["tacos"]["slot"]) == ("Thu", "Low")
    assert [m["id"] for m in moved] == ["tacos"]


def test_picked_dinners_trade_places():
    data = week_of(meal("soup", "soup", day="Mon"), meal("tacos", "tacos", day="Thu"), meal("pie", "pie", "High", "Thu"))
    moved = rules.place(data, "soup", "Thu")
    assert {k: (m["day"], m["slot"]) for k, m in data["meals"].items()} == {"soup": ("Thu", "Confirmed"), "tacos": ("Mon", "Confirmed"), "pie": ("Thu", "High")}
    assert [m["id"] for m in moved] == ["tacos"]


def test_a_picked_dinner_moves_to_an_open_night_and_stays_when_dropped_at_home():
    data = week_of(meal("soup", "soup", day="Mon", already_bought=True))
    assert rules.place(data, "soup", "Mon") == []
    assert rules.place(data, "soup", "Sun") == []
    assert data["meals"]["soup"]["day"] == "Sun" and data["meals"]["soup"]["already_bought"]


def test_dropping_an_idea_replaces_leftovers_but_not_a_dish_added_on_purpose():
    data = week_of(meal("soup", "soup", "Low", "Mon"), meal("left", None, day="Tue", type="Leftovers"), meal("side", "side", day="Tue", added=True))
    moved = rules.place(data, "soup", "Tue")
    assert "left" not in data["meals"] and data["meals"]["side"]["slot"] == "Confirmed"
    assert [m["id"] for m in moved] == ["left"]


def test_other_weeks_are_left_alone():
    data = week_of(meal("soup", "soup", day="Mon"), meal("old", "old", day="Thu", week="2026-12-14"))
    assert rules.place(data, "soup", "Thu") == [] and data["meals"]["old"]["day"] == "Thu"


# One block for one cheese


def dairy(key, name, **extra):
    return {**item(key, "oz", 5.0), "name": name, "category": "Dairy & eggs", **extra}


def dairy_week(*lines, block=True, **changes):
    items = [dairy("g", "Parmesan, grated"), dairy("s", "Parmesan, shredded", package_size=6.0), dairy("f", "Fresh mozzarella"), dairy("m", "Mozzarella, shredded")]
    if block:
        items.append(dairy("b", "Parmesan, block", package_size=8.0, package="8 oz block"))
    data = {
        "ingredients": {i["id"]: {**i, **changes.get(i["id"], {})} for i in items}, "recipes": {}, "meals": {}, "extra": {"recipes": [], "house": {}}, "approvals": {},
    }  # fmt: skip
    for at, (key, qty) in enumerate(lines):
        data["recipes"][f"r{at}"] = recipe(f"r{at}", 4, (key, qty, None))
        data["meals"][f"m{at}"] = meal(f"m{at}", f"r{at}", day=rules.DAYS[at], servings=4)
    return data


def to_buy(data):
    return {line["name"]: (line["need"], line["packages"]) for line in rules.shopping_list(data, WEEK)["buy"]}


def test_two_forms_of_a_cheese_become_one_block():
    data = dairy_week(("g", 3), ("s", 4))
    assert to_buy(data) == {"Parmesan, block": (7, 1)}
    line = rules.shopping_list(data, WEEK)["buy"][0]
    assert rules.said_forms(line) == "3 oz grated and 4 oz shredded" and rules.said_forms(line, amounts=False) == "grated or shredded"
    assert [use["title"] for use in line["uses"]] == ["m0", "m1"]


def test_one_form_is_bought_the_way_the_recipe_wants_it():
    assert to_buy(dairy_week(("g", 3), ("g", 3))) == {"Parmesan, grated": (6, 2)}


def test_fresh_mozzarella_is_not_a_form_of_mozzarella():
    assert to_buy(dairy_week(("f", 5), ("m", 5))) == {"Fresh mozzarella": (5, 1), "Mozzarella, shredded": (5, 1)}


def test_a_form_in_the_house_needs_no_block():
    assert to_buy(dairy_week(("g", 3), ("s", 6), g={"have_it": True})) == {"Parmesan, shredded": (6, 1)}
    assert to_buy(dairy_week(("g", 3), ("s", 6), g={"on_hand": 3})) == {"Parmesan, shredded": (6, 1)}


def test_a_little_on_hand_counts_toward_the_block():
    line = rules.shopping_list(dairy_week(("g", 3), ("s", 6), g={"on_hand": 1}), WEEK)["buy"][0]
    assert (line["name"], line["need"], line["on_hand"], line["own_on_hand"], line["packages"]) == ("Parmesan, block", 9, 1, None, 1)


def test_a_block_in_the_house_covers_every_form():
    assert to_buy(dairy_week(("g", 3), ("s", 6), b={"have_it": True})) == {}


def test_slices_are_weighed_from_their_package():
    data = dairy_week(("g", 3), ("s", 6), s={"name": "Parmesan, sliced", "unit": "count", "package": "8 oz pack (about 12 slices)", "package_size": 12})
    assert to_buy(data) == {"Parmesan, block": (7, 1)}


def test_a_cheese_in_several_forms_gets_a_block_once():
    assert rules.missing_blocks(dairy_week(block=False)) == ["Parmesan"]
    assert rules.missing_blocks(dairy_week()) == []


def test_without_a_block_nothing_is_lost():
    assert to_buy(dairy_week(("g", 3), ("s", 6), block=False)) == {"Parmesan, grated": (3, 1), "Parmesan, shredded": (6, 1)}
