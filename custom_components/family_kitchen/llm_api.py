"""The kitchen tool set offered to AI apps such as Claude.

Home Assistant's own MCP server gives every registered tool set its own address,
so an app connected to /api/mcp/family_kitchen is offered these tools and no others.

What the tools can do is in assistant.py. Tools that change something are only
offered when "Let AI apps make changes" is on in the integration's settings.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any, override

from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util
import voluptuous as vol

from . import rules
from .assistant import Assistant
from .const import DOMAIN, LLM_API_ID, NAME
from .data import ConnectionLog
from .rules import Data
from .store import Kitchen, KitchenError

PROMPT = (
    "Family Kitchen holds this family's recipes, weekly dinners and shopping list. Read before you write, and use "
    "names exactly as they are given. Home Assistant does the shopping math; don't work out packages yourself. "
    "Only the family picks dinners, approves the list and makes a recipe a Favorite, on the pages in Home Assistant. "
    "Never check out a store cart. Never invent recipe, plan or shopping data: if you can't read something, ask."
)


def _text(most: int = 200, least: int = 1) -> Any:
    return vol.All(str, vol.Length(min=least, max=most))


def _list(what: Any, most: int, least: int = 0) -> Any:
    return vol.All([what], vol.Length(min=least, max=most))


AMOUNT = vol.All(vol.Coerce(float), vol.Range(min=0, max=100000))
MEALS = ("Dinner", "Breakfast", "Lunch", "Snack", "Drink")
WEEK = "The Monday the week starts on, like 2026-12-21. Leave it out for the week being shopped now."
LIST = f"{WEEK} Use 'extra' for the list outside the weekly plan."

NEW_ITEM = vol.Schema(
    {
        vol.Required("name"): _text(100),
        vol.Required("aisle"): vol.In(rules.CATEGORIES),
        vol.Required("unit", description="The unit it's counted in for shopping. Use the kind recipes use."): vol.In(rules.UNITS),
        vol.Required("package", description="What to pick up at the store, with its size, like '0.5 oz jar'."): _text(100),
        vol.Required("package_holds", description="How much of the unit is in one package."): AMOUNT,
        vol.Optional("always_in_the_house", description="True only for staples such as oil or common spices.", default=False): bool,
        vol.Optional("really_new", description="Only after an error said it looks like one that exists, and it is a different thing.", default=False): bool,
    }
)
INGREDIENT = vol.Schema(
    {
        vol.Required("wording", description="The recipe's own words, amount included, like '2 cups shredded cheddar'. Start with '# ' for a heading such as '# For the sauce'."): _text(300),
        vol.Optional("item", description="The exact name from find_ingredients or new_items. Leave out only for what is never bought, such as water."): _text(100),
        vol.Optional("qty", description="The amount for the whole recipe, in the item's unit. For a choice, the full amount of this version. Leave it out when the wording already has the same kind of unit (tsp, tbsp and cups; or oz and lb): Home Assistant converts it."): AMOUNT,
        vol.Optional("choice", description="Only for either/or ingredients, like 'Meat: Beef' and 'Meat: Venison'. Give each version its own entry, with the same words before the colon. The family picks one, or splits it, for each dinner."): _text(80),
        vol.Optional("usual", description="True on the one version to buy when nobody picks: what the recipe itself calls for."): bool,
    }
)
DETAILS: dict[Any, Any] = {
    vol.Optional("servings", description="How many it serves, as the recipe says. Leave out if it doesn't say: don't guess."): AMOUNT,
    vol.Optional("effort", description="Work for the cook, not oven time."): vol.In(rules.EFFORTS),
    vol.Optional("meal_types"): _list(vol.In(MEALS), 5, 1),
    vol.Optional("protein", description="Like Chicken, Beef, Venison, Vegetarian."): _text(40),
    vol.Optional("total_time", description="Like '45 min' or '8 hr slow cooker'."): _text(100),
    vol.Optional("about", description="One or two sentences in your own words."): _text(600),
    vol.Optional("steps", description="The steps in order, in your own words, with every temperature and time. '# ' starts a heading."): _list(_text(2000), 60),
    vol.Optional("notes"): _list(_text(1000), 20),
    vol.Optional("source", description="The book and page, site or person it came from."): _text(200),
    vol.Optional("source_link"): _text(500),
    vol.Optional("pairs_with"): _text(300),
}


@dataclass(frozen=True)
class Spec:
    """One tool: what it's called, what it takes and what it runs."""

    name: str
    title: str
    description: str
    parameters: vol.Schema
    run: Callable[[Assistant, Data, str], Data]
    writes: bool = False
    repeatable: bool = True


def _week(args: Data) -> str | None:
    if (value := args.get("week")) is None:
        return None
    try:
        day = date.fromisoformat(value)
    except ValueError as err:
        raise KitchenError("week has to be a date like 2026-12-21.") from err
    if day.weekday():
        raise KitchenError(f"{value} isn't a Monday. That week starts on {rules.monday(day)}.")
    return day.isoformat()


def _list_name(args: Data) -> str | None:
    """A week, or the extra list."""
    return rules.EXTRA if args.get("week") == rules.EXTRA else _week(args)


def _items(args: Data) -> Data:
    """Turn the tool's words for a new ingredient into the kitchen's."""
    if "new_items" in args:
        args["new_items"] = [
            {"name": new["name"], "category": new["aisle"], "unit": new["unit"], "package": new["package"], "package_size": new["package_holds"], "staple": new["always_in_the_house"], "really_new": new["really_new"]}
            for new in args["new_items"]
        ]
    return args


SPECS = (
    Spec(
        "get_plan",
        "See the week's dinners",
        "One week's dinners by day: what the family picked, the options they still have, either/or choices and what is being bought for them, nights without a dinner, what will be left over from "
        "packages they'll open, what they ate in the last five weeks, and whether the shopping list is approved.",
        vol.Schema({vol.Optional("week", description=WEEK): str}),
        lambda kitchen, args, by: kitchen.plan(_week(args)),
    ),
    Spec(
        "find_recipes",
        "Find recipes",
        "Recipes in short, with how often each was cooked and how it was rated. Every filter is optional. Set with_ingredients to choose dinners that share "
        "ingredients. to_fix counts what is wrong with a recipe; get_recipe says what.",
        vol.Schema(
            {
                vol.Optional("search", description="Words from the name, protein or ingredients."): _text(100),
                vol.Optional("meal_type"): vol.In(MEALS),
                vol.Optional("tier", description="Favorites are chosen by the family. Bulk came from cookbook pages, photos and screenshots. To try were found or suggested."): vol.In(rules.TIERS),
                vol.Optional("effort"): vol.In(rules.EFFORTS),
                vol.Optional("with_ingredients", default=False): bool,
            }
        ),
        lambda kitchen, args, by: kitchen.recipes(args.get("search"), args.get("meal_type"), args.get("tier"), args.get("effort"), args["with_ingredients"]),
    ),
    Spec(
        "get_recipe",
        "Read a recipe",
        "One recipe in full: ingredients in its own words, the numbered shopping lines behind them, steps, notes and anything that needs fixing.",
        vol.Schema({vol.Required("recipe", description="Its exact name."): _text(200)}),
        lambda kitchen, args, by: kitchen.recipe(args["recipe"]),
    ),
    Spec(
        "find_ingredients",
        "Find ingredients",
        "What the shopping side knows, with the unit each is counted in and what one package holds. Look here before adding a recipe, so that "
        "the same thing isn't added twice under two names. Without a search it returns all of them.",
        vol.Schema({vol.Optional("search", description="One or two words, like 'cheddar'."): _text(100)}),
        lambda kitchen, args, by: kitchen.ingredients(args.get("search")),
    ),
    Spec(
        "get_shopping_list",
        "Read the shopping list",
        "The list the family approved, in whole packages. Only shop when status is 'approved', and only from 'buy'. Otherwise it says what has to happen first.",
        vol.Schema({vol.Optional("week", description=LIST): str}),
        lambda kitchen, args, by: kitchen.shopping_list(_list_name(args)),
    ),
    Spec(
        "add_recipe",
        "Add a recipe",
        "Adds a recipe to 'To try' or 'Bulk'. Copy every ingredient, one entry each, and match it to an item from find_ingredients, or describe it once in "
        "new_items. Nothing is saved if anything is wrong. Afterwards, compare the returned shopping lines with the original and settle what is in to_fix.",
        vol.Schema(
            {
                vol.Required("name"): _text(200),
                vol.Optional("tier", description="Bulk for a recipe the family handed over from a cookbook page, photo or screenshot. To try for one you found. Only the family makes Favorites.", default="To try"): vol.In(("To try", "Bulk")),
                vol.Required("ingredients"): _list(INGREDIENT, 80, 1),
                vol.Optional("new_items", description="Ingredients the shopping side doesn't know yet."): _list(NEW_ITEM, 40),
                **DETAILS,
            }
        ),
        lambda kitchen, args, by: kitchen.add_recipe(_items(args), by),
        writes=True,
        repeatable=False,
    ),
    Spec(
        "correct_recipe",
        "Correct a recipe",
        "Changes parts of a recipe and leaves the rest alone. Read it with get_recipe first: line numbers come from its shopping_lines, and each line's item name has to match. "
        "The family sees what changed and can undo it. It can't delete a recipe or make it a Favorite.",
        vol.Schema(
            {
                vol.Required("recipe", description="Its exact name."): _text(200),
                vol.Optional("details", description="Only what should change."): vol.Schema({vol.Optional("name"): _text(200), **DETAILS}),
                vol.Optional("change_lines", description="New amount, wording or item for a shopping line."): _list(
                    vol.Schema(
                        {
                            vol.Required("line"): vol.All(vol.Coerce(int), vol.Range(min=1, max=200)),
                            vol.Required("item", description="The item on that line now."): _text(100),
                            vol.Optional("new_item", description="Another item to use instead."): _text(100),
                            vol.Optional("qty", description="In the item's unit, for the whole recipe."): AMOUNT,
                            vol.Optional("wording"): _text(300),
                            vol.Optional("choice", description="Makes this line one version of an either/or, like 'Meat: Beef'. Add the other versions with add_ingredients."): _text(80),
                            vol.Optional("usual"): bool,
                        }
                    ),
                    80,
                ),
                vol.Optional("remove_lines"): _list(vol.Schema({vol.Required("line"): vol.All(vol.Coerce(int), vol.Range(min=1, max=200)), vol.Required("item"): _text(100)}), 80),
                vol.Optional("add_ingredients"): _list(INGREDIENT, 80),
                vol.Optional("new_items"): _list(NEW_ITEM, 40),
                vol.Optional("ingredients_as_written", description="Replaces the whole list people read while cooking. Shopping lines stay as they are."): _list(_text(300), 100, 1),
            }
        ),
        lambda kitchen, args, by: kitchen.correct_recipe(_items(args), by),
        writes=True,
    ),
    Spec(
        "suggest_dinners",
        "Suggest dinners",
        "Puts up to three options on each day you name, for the family to pick from. New options replace the old ones on those days; dinners they already picked stay. "
        "Give each day one low, one medium and one high effort option where you can. Suggesting doesn't put anything on the shopping list.",
        vol.Schema(
            {
                vol.Required("week", description="The Monday the week starts on, like 2026-12-28."): str,
                vol.Required("dinners"): _list(
                    vol.Schema(
                        {
                            vol.Required("day"): vol.In(rules.DAYS),
                            vol.Required("recipe", description="Its exact name."): _text(200),
                            vol.Optional("why", description="One short reason, like 'Uses up the spinach'."): _text(200),
                            vol.Optional("choices", description="Which versions you suggest, like ['Meat: Venison'], when it isn't the usual one. Two from the same choice means half of each. The family can change it."): _list(_text(80), 10),
                        }
                    ),
                    21,
                    1,
                ),
            }
        ),
        lambda kitchen, args, by: kitchen.suggest(_week(args) or "", args["dinners"], by),
        writes=True,
    ),
    Spec(
        "shop_for_recipes",
        "Shop outside the plan",
        "Starts a separate shopping list for recipes outside the weekly plan, such as a party or a weekend cook, with the servings asked for. "
        "It doesn't touch the week's dinners or their list. The family ticks what they have and approves it before you shop.",
        vol.Schema(
            {
                vol.Required("recipes"): _list(
                    vol.Schema(
                        {
                            vol.Required("recipe", description="Its exact name."): _text(200),
                            vol.Optional("servings", description="How many to shop for. Leave out for the whole recipe."): AMOUNT,
                            vol.Optional("choices", description="Like ['Meat: Venison'], when it isn't the usual version."): _list(_text(80), 10),
                        }
                    ),
                    20,
                    1,
                ),
                vol.Optional("add_to_the_list", description="True adds to what is on the extra list. Otherwise it starts over.", default=False): bool,
            }
        ),
        lambda kitchen, args, by: kitchen.shop_for(args["recipes"], args["add_to_the_list"], by),
        writes=True,
    ),
    Spec(
        "report_cart",
        "Report the store cart",
        "Compares the store's cart with the approved list and shows the family the result. Report the whole cart each time, exactly as the store's cart page shows it. "
        "Don't convert sizes or decide whether it's enough: Home Assistant does that and returns what to fix.",
        vol.Schema(
            {
                vol.Optional("week", description=LIST): str,
                vol.Required("items"): _list(
                    vol.Schema(
                        {
                            vol.Required("item", description="The name on the approved list, or the product's own name if it isn't on the list."): _text(100),
                            vol.Required("product", description="The product's full name on the store's page."): _text(200),
                            vol.Required("size", description="The size of one, as printed on the page, like '15.5 oz', '2 lb', '12 ct', 'each' or 'per lb'."): _text(80),
                            vol.Required("count", description="How many are in the cart. 0 if it couldn't be found."): AMOUNT,
                            vol.Optional("substitute", description="True if it isn't the product the list means.", default=False): bool,
                            vol.Optional("note"): _text(200),
                        }
                    ),
                    150,
                    1,
                ),
            }
        ),
        lambda kitchen, args, by: kitchen.report_cart(_list_name(args), args["items"], by),
        writes=True,
    ),
)


class KitchenTool(llm.Tool):
    """A tool that reads or changes the kitchen."""

    integration = DOMAIN

    def __init__(self, spec: Spec, assistant: Assistant, log: ConnectionLog) -> None:
        """Initialize the tool."""
        self.name, self.title, self.description = spec.name, spec.title, spec.description
        self.parameters = spec.parameters
        # Nothing here destroys anything: options are offers, and recipe changes can be undone.
        self.annotations = llm.ToolAnnotations(read_only=not spec.writes, destructive=False, idempotent=spec.repeatable, open_world=False)
        self._run = spec.run
        self._assistant = assistant
        self._log = log

    @override
    async def async_call(self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext) -> llm.ToolResult:
        """Check what was sent, run it and note the visit."""
        args = self.parameters(tool_input.tool_args)
        user = await _user(hass, llm_context)
        self._log.async_record_read(user)
        return llm.ToolResult(data=self._run(self._assistant, args, user or "An AI app"))


async def _user(hass: HomeAssistant, llm_context: llm.LLMContext) -> str | None:
    if llm_context.context and llm_context.context.user_id:
        user = await hass.auth.async_get_user(llm_context.context.user_id)
        return user.name if user else None
    return None


class CheckConnectionTool(llm.Tool):
    """Return the connection code shown in Home Assistant."""

    name = "check_connection"
    title = "Check the Family Kitchen connection"
    description = (
        "Checks that Family Kitchen in Home Assistant can be reached. Returns the "
        "connection code that Home Assistant shows on the Family Kitchen device. "
        "Report the code exactly as returned. Changes nothing in the house."
    )
    integration = DOMAIN
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    def __init__(self, log: ConnectionLog, changes: bool) -> None:
        """Initialize the tool."""
        self._log = log
        self._changes = changes

    @override
    async def async_call(self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext) -> llm.ToolResult:
        """Return the code and note the read."""
        user = await _user(hass, llm_context)
        self._log.async_record_read(user)
        return llm.ToolResult(
            data={
                "connected": True,
                "connection_code": self._log.code,
                "home_assistant_time": dt_util.now().isoformat(timespec="seconds"),
                "signed_in_as": user,
                "may_make_changes": self._changes,
            }
        )


class FamilyKitchenAPI(llm.API):
    """The Family Kitchen tool set."""

    def __init__(self, hass: HomeAssistant, log: ConnectionLog, kitchen: Kitchen, changes: bool) -> None:
        """Initialize the tool set."""
        super().__init__(hass=hass, id=LLM_API_ID, name=NAME, requires_admin=True)
        assistant = Assistant(kitchen)
        self._tools: list[llm.Tool] = [CheckConnectionTool(log, changes), *(KitchenTool(spec, assistant, log) for spec in SPECS if changes or not spec.writes)]

    @override
    async def async_get_api_instance(self, llm_context: llm.LLMContext) -> llm.APIInstance:
        """Return the tools."""
        return llm.APIInstance(api=self, api_prompt=PROMPT, llm_context=llm_context, tools=list(self._tools))
