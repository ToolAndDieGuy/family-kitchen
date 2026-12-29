"""What the pages can ask for and change (`family_kitchen/...`).

Any logged-in person can plan dinners and approve the list. Loading and saving
the whole kitchen is for administrators. AI apps can't reach these commands:
they only get the tools in llm_api.py, which can't delete anything.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from functools import wraps
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
import voluptuous as vol

from . import rules
from .const import DOMAIN
from .editing import Editor
from .store import Kitchen, KitchenError

type Message = dict[str, Any]
type Connection = websocket_api.ActiveConnection


def _week(value: Any) -> str:
    try:
        day = date.fromisoformat(value)
    except (TypeError, ValueError) as err:
        raise vol.Invalid("not a date") from err
    if day.weekday():
        raise vol.Invalid("a week is named by its Monday")
    return day.isoformat()


def _list(value: Any) -> str:
    """A week, or the extra list."""
    return rules.EXTRA if value == rules.EXTRA else _week(value)


ID = vol.All(str, vol.Length(min=1, max=64))
NUMBER = vol.Any(int, float)


def _kitchen(hass: HomeAssistant) -> Kitchen:
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        return entry.runtime_data.kitchen
    raise KitchenError("Family Kitchen isn't running.")


def _command(schema: dict[Any, Any], admin: bool = False) -> Callable[..., Any]:
    """Register the shape of a command, and turn a KitchenError into a readable answer."""

    def wrap(func: Callable[[Kitchen, Connection, Message], Any]) -> Any:
        @callback
        @wraps(func)
        def handle(hass: HomeAssistant, connection: Connection, msg: Message) -> None:
            try:
                connection.send_result(msg["id"], func(_kitchen(hass), connection, msg))
            except KitchenError as err:
                connection.send_error(msg["id"], "family_kitchen", str(err))

        handler: Any = websocket_api.require_admin(handle) if admin else handle
        return websocket_api.websocket_command(schema)(handler)

    return wrap


@websocket_api.websocket_command({vol.Required("type"): "family_kitchen/subscribe", vol.Optional("week"): vol.Any(None, _week)})
@callback
def ws_subscribe(hass: HomeAssistant, connection: Connection, msg: Message) -> None:
    """Send the overview now and after every change."""
    try:
        kitchen = _kitchen(hass)
    except KitchenError as err:
        connection.send_error(msg["id"], "family_kitchen", str(err))
        return

    @callback
    def send() -> None:
        if kitchen.closed:
            connection.send_message(websocket_api.event_message(msg["id"], {"closed": True}))
            return
        view = {**kitchen.overview(msg.get("week")), "admin": connection.user.is_admin}
        connection.send_message(websocket_api.event_message(msg["id"], view))

    connection.subscriptions[msg["id"]] = kitchen.async_listen(send)
    connection.send_result(msg["id"])
    send()


@_command({vol.Required("type"): "family_kitchen/recipe", vol.Required("recipe"): ID, vol.Optional("batches", default=1): vol.All(NUMBER, vol.Range(min=0.01, max=100))})
def ws_recipe(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """One recipe in full."""
    return kitchen.recipe(msg["recipe"], msg["batches"])


@_command(
    {
        vol.Required("type"): "family_kitchen/meal",
        vol.Required("meal"): ID,
        vol.Required("action"): vol.In(("confirm", "put_back", "carry_over", "servings", "cooked", "rate", "move", "pick")),
        vol.Optional("value"): vol.Any(None, bool, NUMBER, str, {vol.Required("group"): str, vol.Required("options"): vol.All([str], vol.Length(max=10))}),
    }
)
def ws_meal(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Change one dinner."""
    kitchen.meal(msg["meal"], msg["action"], msg.get("value"))


@_command(
    {
        vol.Required("type"): "family_kitchen/add_meal",
        vol.Required("week"): _week,
        vol.Required("day"): vol.In(rules.DAYS),
        vol.Optional("recipe"): vol.Any(None, ID),
        vol.Optional("servings"): vol.Any(None, NUMBER),
    }
)
def ws_add_meal(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Plan a recipe or a leftovers night."""
    key = kitchen.add_meal(msg["week"], msg["day"], msg.get("recipe"))
    if msg.get("servings"):
        kitchen.meal(key, "servings", msg["servings"])
    return key


@_command(
    {
        vol.Required("type"): "family_kitchen/place",
        vol.Required("week"): _week,
        vol.Required("day"): vol.In(rules.DAYS),
        vol.Optional("meal"): vol.Any(None, ID),
        vol.Optional("leftovers_of"): vol.Any(None, ID),
    }
)
def ws_place(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Put a dinner on a day, or a leftovers night when there is no dinner."""
    return Editor(kitchen).place(msg.get("meal"), msg["week"], msg["day"], msg.get("leftovers_of"))


@_command({vol.Required("type"): "family_kitchen/try_out", vol.Required("week"): _week, vol.Optional("meal"): vol.Any(None, ID)})
def ws_try_out(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """What the week would cost with a dinner on each day. Changes nothing."""
    return kitchen.try_out(msg.get("meal"), msg["week"])


@_command({vol.Required("type"): "family_kitchen/set_brand", vol.Required("ingredient"): ID, vol.Optional("brand"): vol.Any(None, vol.All(str, vol.Length(max=60))), vol.Optional("choose", default=False): bool})
def ws_set_brand(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Choose the brand of an ingredient, or ask which brands there are."""
    kitchen.set_brand(msg["ingredient"], msg.get("brand"), msg["choose"])


@_command(
    {
        vol.Required("type"): "family_kitchen/edit_size",
        vol.Required("ingredient"): ID,
        vol.Required("size"): ID,
        vol.Required("changes"): {vol.Optional("holds"): NUMBER, vol.Optional("price"): NUMBER, vol.Optional("remove"): bool},
    }
)
def ws_edit_size(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Correct a size on file."""
    kitchen.edit_size(msg["ingredient"], msg["size"], msg["changes"])


@_command(
    {
        vol.Required("type"): "family_kitchen/settings",
        vol.Required("changes"): {
            vol.Optional("brand"): vol.All(str, vol.Length(max=60)),
            vol.Optional("stale_days"): vol.All(int, vol.Range(min=1, max=365)),
            vol.Optional("servings"): NUMBER,
            vol.Optional("dinner_time"): vol.Match(r"^([01]\d|2[0-3]):[0-5]\d$"),
        },
    }
)
def ws_settings(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Change what the whole kitchen goes by."""
    kitchen.set_settings(msg["changes"])


@_command({vol.Required("type"): "family_kitchen/load_research", vol.Required("text"): vol.All(str, vol.Length(max=2_000_000))}, admin=True)
def ws_load_research(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Load the price or brand file an AI app kept."""
    return kitchen.load_research(msg["text"])


@_command({vol.Required("type"): "family_kitchen/start_week", vol.Required("week"): _week})
def ws_start_week(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Move on to a week."""
    return kitchen.start_week(msg["week"])


@_command(
    {
        vol.Required("type"): "family_kitchen/ingredient",
        vol.Required("ingredient"): ID,
        vol.Required("changes"): vol.Schema(
            {
                vol.Optional("have_it"): bool,
                vol.Optional("staple"): bool,
                vol.Optional("size_checked"): bool,
                vol.Optional("on_hand"): vol.Any(None, NUMBER),
                vol.Optional("package"): vol.All(str, vol.Length(min=1, max=100)),
                vol.Optional("package_size"): NUMBER,
            }
        ),
    }
)
def ws_ingredient(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Change what is in the house, or what the store sells."""
    kitchen.ingredient(msg["ingredient"], dict(msg["changes"]))


@_command({vol.Required("type"): "family_kitchen/approve", vol.Required("week"): _list, vol.Required("fingerprint"): str})
def ws_approve(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Approve the list the person is looking at."""
    kitchen.approve(msg["week"], msg["fingerprint"], connection.user.name or "Someone")


@_command({vol.Required("type"): "family_kitchen/withdraw", vol.Required("week"): _list})
def ws_withdraw(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Take an approval back."""
    kitchen.withdraw(msg["week"])


PICK = {vol.Required("group"): str, vol.Required("options"): vol.All([str], vol.Length(max=10))}


@_command({vol.Required("type"): "family_kitchen/extra_add", vol.Required("recipe"): ID})
def ws_extra_add(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Shop for a recipe outside the plan."""
    kitchen.extra_add(msg["recipe"])


@_command({vol.Required("type"): "family_kitchen/extra_change", vol.Required("entry"): ID, vol.Required("action"): vol.In(("servings", "pick", "remove")), vol.Optional("value"): vol.Any(None, NUMBER, PICK)})
def ws_extra_change(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Change one recipe on the extra list."""
    kitchen.extra_change(msg["entry"], msg["action"], msg.get("value"))


@_command({vol.Required("type"): "family_kitchen/extra_house", vol.Required("ingredient"): ID, vol.Required("changes"): vol.Schema({vol.Optional("have_it"): bool, vol.Optional("on_hand"): vol.Any(None, NUMBER)})})
def ws_extra_house(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Say what is in the house, for the extra list."""
    kitchen.extra_house(msg["ingredient"], dict(msg["changes"]))


@_command({vol.Required("type"): "family_kitchen/extra_clear"})
def ws_extra_clear(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Finish the extra list."""
    kitchen.extra_clear()


@_command({vol.Required("type"): "family_kitchen/extra_again", vol.Required("run"): ID})
def ws_extra_again(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Use an earlier extra list again."""
    kitchen.extra_again(msg["run"])


def _text(longest: int) -> vol.All:
    return vol.All(str, vol.Length(max=longest))


CATEGORY_FIELDS = {
    vol.Optional("tier"): vol.In(rules.TIERS),
    vol.Optional("effort"): vol.Any(None, vol.In(rules.EFFORTS)),
    vol.Optional("protein"): vol.Any(None, _text(40)),
    vol.Optional("batch"): vol.Any(None, vol.In((rules.WHOLE, rules.SCALE))),
}
TEXTS = vol.All([_text(5000)], vol.Length(max=200))
RECIPE_FIELDS = {
    **CATEGORY_FIELDS,
    vol.Optional("name"): _text(200),
    vol.Optional("servings"): vol.Any(None, NUMBER),
    vol.Optional("meal_types"): vol.All([_text(40)], vol.Length(max=12)),
    vol.Optional("about"): vol.Any(None, _text(5000)),
    vol.Optional("total_time"): vol.Any(None, _text(100)),
    vol.Optional("source"): vol.Any(None, _text(300)),
    vol.Optional("source_link"): vol.Any(None, _text(1000)),
    vol.Optional("pairs_with"): vol.Any(None, _text(1000)),
    vol.Optional("nutrition"): {vol.In(("calories", "protein", "carbs", "fat")): vol.Any(None, NUMBER)},
    vol.Optional("steps"): TEXTS,
    vol.Optional("notes"): TEXTS,
}


@_command({vol.Required("type"): "family_kitchen/edit_recipe", vol.Required("recipe"): ID, vol.Required("changes"): RECIPE_FIELDS, vol.Optional("was"): dict})
def ws_edit_recipe(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Change any of a recipe's own fields."""
    return Editor(kitchen).edit_recipe(msg["recipe"], dict(msg["changes"]), msg.get("was"))


@_command(
    {
        vol.Required("type"): "family_kitchen/edit_recipes",
        vol.Required("recipes"): vol.All([ID], vol.Length(min=1, max=1000)),
        vol.Optional("changes", default=dict): CATEGORY_FIELDS,
        vol.Optional("meal"): {vol.Required("name"): _text(40), vol.Required("on"): bool},
    }
)
def ws_edit_recipes(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Change the categories of several recipes together."""
    return Editor(kitchen).edit_recipes(msg["recipes"], dict(msg["changes"]), msg.get("meal"))


@_command({vol.Required("type"): "family_kitchen/undo", vol.Required("undo"): ID})
def ws_undo(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Take a change back."""
    Editor(kitchen).undo(msg["undo"])


@_command({vol.Required("type"): "family_kitchen/new_recipe", vol.Required("name"): _text(200)})
def ws_new_recipe(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Start an empty recipe."""
    return {"id": Editor(kitchen).new_recipe(msg["name"])}


@_command({vol.Required("type"): "family_kitchen/delete_recipe", vol.Required("recipe"): ID})
def ws_delete_recipe(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Move a recipe to Recently deleted."""
    Editor(kitchen).delete_recipe(msg["recipe"], connection.user.name or "Someone")


@_command({vol.Required("type"): "family_kitchen/restore_recipe", vol.Required("recipe"): ID})
def ws_restore_recipe(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Bring a deleted recipe back."""
    Editor(kitchen).restore_recipe(msg["recipe"])


@_command(
    {
        vol.Required("type"): "family_kitchen/edit_written",
        vol.Required("recipe"): ID,
        vol.Required("index"): vol.All(int, vol.Range(min=0)),
        vol.Optional("was"): vol.Any(None, _text(1000)),
        vol.Optional("text"): vol.Any(None, _text(1000)),
    }
)
def ws_edit_written(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Change, add or remove a line of the ingredient list, and what is bought for it."""
    return Editor(kitchen).edit_written(msg["recipe"], msg["index"], msg.get("was"), msg.get("text"))


@_command(
    {
        vol.Required("type"): "family_kitchen/move_written",
        vol.Required("recipe"): ID,
        vol.Required("field"): vol.In(("written", "steps", "notes")),
        vol.Required("index"): vol.All(int, vol.Range(min=0)),
        vol.Required("was"): _text(5000),
        vol.Required("to"): vol.All(int, vol.Range(min=0)),
    }
)
def ws_move_written(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Change the order of the ingredients, steps or notes."""
    return Editor(kitchen).move_written(msg["recipe"], msg["field"], msg["index"], msg["was"], msg["to"])


@_command(
    {
        vol.Required("type"): "family_kitchen/swap_line",
        vol.Required("recipe"): ID,
        vol.Required("line"): int,
        vol.Required("ingredient"): vol.Any(None, ID),
        vol.Required("new"): ID,
        vol.Required("qty"): NUMBER,
    }
)
def ws_swap_line(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Buy a different ingredient on a line."""
    return Editor(kitchen).swap_line(msg["recipe"], msg["line"], msg["ingredient"], msg["new"], msg["qty"])


@_command({vol.Required("type"): "family_kitchen/pantry"})
def ws_pantry(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Every ingredient in full."""
    return Editor(kitchen).pantry()


NEW_INGREDIENT = {
    vol.Required("name"): vol.All(str, vol.Length(min=1, max=100)),
    vol.Required("category"): vol.In(rules.CATEGORIES),
    vol.Required("unit"): vol.In(rules.UNITS),
    vol.Required("package_size"): NUMBER,
    vol.Optional("package", default=""): _text(100),
    vol.Optional("staple", default=False): bool,
}


@_command({vol.Required("type"): "family_kitchen/new_ingredient", vol.Required("new"): NEW_INGREDIENT})
def ws_new_ingredient(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Add an ingredient."""
    return {"id": Editor(kitchen).new_ingredient(msg["new"])}


@_command(
    {
        vol.Required("type"): "family_kitchen/edit_ingredient",
        vol.Required("ingredient"): ID,
        vol.Required("changes"): {
            vol.Optional("name"): _text(100),
            vol.Optional("category"): vol.In(rules.CATEGORIES),
            vol.Optional("unit"): vol.In(rules.UNITS),
            vol.Optional("package"): vol.All(str, vol.Length(min=1, max=100)),
            vol.Optional("package_size"): NUMBER,
            vol.Optional("staple"): bool,
            vol.Optional("have_it"): bool,
            vol.Optional("size_checked"): bool,
            vol.Optional("on_hand"): vol.Any(None, NUMBER),
            vol.Optional("price"): vol.Any(None, NUMBER),
            vol.Optional("pinned"): bool,
            vol.Optional("keeps"): vol.Any(None, _text(40)),
            vol.Optional("notes"): vol.Any(None, _text(1000)),
        },
    }
)
def ws_edit_ingredient(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Change anything about an ingredient."""
    Editor(kitchen).edit_ingredient(msg["ingredient"], dict(msg["changes"]))


@_command({vol.Required("type"): "family_kitchen/delete_ingredient", vol.Required("ingredient"): ID})
def ws_delete_ingredient(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Remove an ingredient nothing uses."""
    Editor(kitchen).delete_ingredient(msg["ingredient"])


@_command(
    {
        vol.Required("type"): "family_kitchen/edit_line",
        vol.Required("recipe"): ID,
        vol.Required("line"): int,
        vol.Required("ingredient"): vol.Any(None, ID),
        vol.Optional("qty"): NUMBER,
        vol.Optional("checked"): bool,
    }
)
def ws_edit_line(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Correct or accept one shopping amount."""
    kitchen.edit_line(msg["recipe"], msg["line"], msg["ingredient"], msg.get("qty"), msg.get("checked"))


@_command({vol.Required("type"): "family_kitchen/set_photo", vol.Required("recipe"): ID, vol.Required("photo"): vol.Any(None, ID)})
def ws_set_photo(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Show an uploaded picture on a recipe, or take it off."""
    kitchen.set_photo(msg["recipe"], msg["photo"])


@_command({vol.Required("type"): "family_kitchen/ingredients"})
def ws_ingredients(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Everything that can go on a shopping line."""
    return kitchen.ingredients()


@_command(
    {
        vol.Required("type"): "family_kitchen/add_line",
        vol.Required("recipe"): ID,
        vol.Required("qty"): NUMBER,
        vol.Optional("wording", default=""): vol.All(str, vol.Length(max=300)),
        vol.Exclusive("ingredient", "what"): ID,
        vol.Exclusive("new", "what"): NEW_INGREDIENT,
        vol.Optional("instead_of"): vol.Schema({vol.Required("line"): int, vol.Required("ingredient"): vol.Any(None, ID)}),
    }
)
def ws_add_line(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Put an ingredient on a recipe's shopping side."""
    kitchen.add_line(msg["recipe"], msg["wording"], msg["qty"], msg.get("ingredient"), msg.get("new"), msg.get("instead_of"))


@_command({vol.Required("type"): "family_kitchen/make_usual", vol.Required("recipe"): ID, vol.Required("line"): int, vol.Required("ingredient"): vol.Any(None, ID)})
def ws_make_usual(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Choose which version is bought when nobody picks one."""
    kitchen.make_usual(msg["recipe"], msg["line"], msg["ingredient"])


@_command(
    {
        vol.Required("type"): "family_kitchen/remove_line",
        vol.Required("recipe"): ID,
        vol.Required("line"): int,
        vol.Required("ingredient"): vol.Any(None, ID),
    }
)
def ws_remove_line(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Take an ingredient off a recipe's shopping side."""
    kitchen.remove_line(msg["recipe"], msg["line"], msg["ingredient"])


@_command({vol.Required("type"): "family_kitchen/ignore_missing", vol.Required("recipe"): ID, vol.Required("wording"): vol.All(str, vol.Length(max=1000))})
def ws_ignore_missing(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Say that something in the recipe's list never needs buying."""
    kitchen.ignore_missing(msg["recipe"], msg["wording"])


@_command({vol.Required("type"): "family_kitchen/review", vol.Required("recipe"): ID, vol.Required("action"): vol.In(("ok", "undo"))})
def ws_review(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Settle a recipe an AI app added or changed."""
    kitchen.review(msg["recipe"], msg["action"])


@_command({vol.Required("type"): "family_kitchen/learn_size", vol.Required("week"): _list, vol.Required("ingredient"): ID})
def ws_learn_size(kitchen: Kitchen, connection: Connection, msg: Message) -> None:
    """Keep the package size that was in the cart."""
    kitchen.learn_size(msg["week"], msg["ingredient"])


@_command({vol.Required("type"): "family_kitchen/import", vol.Required("file"): dict, vol.Optional("replace", default=False): bool}, admin=True)
def ws_import(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """Load a kitchen file."""
    return kitchen.import_file(msg["file"], msg["replace"])


@_command({vol.Required("type"): "family_kitchen/export"}, admin=True)
def ws_export(kitchen: Kitchen, connection: Connection, msg: Message) -> Any:
    """The whole kitchen as one file."""
    return kitchen.export_file()


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register every command."""
    for command in (
        ws_subscribe,
        ws_recipe,
        ws_meal,
        ws_add_meal,
        ws_place,
        ws_try_out,
        ws_set_brand,
        ws_edit_size,
        ws_settings,
        ws_load_research,
        ws_start_week,
        ws_ingredient,
        ws_approve,
        ws_withdraw,
        ws_edit_recipe,
        ws_edit_recipes,
        ws_undo,
        ws_new_recipe,
        ws_delete_recipe,
        ws_restore_recipe,
        ws_edit_written,
        ws_move_written,
        ws_swap_line,
        ws_pantry,
        ws_new_ingredient,
        ws_edit_ingredient,
        ws_delete_ingredient,
        ws_extra_add,
        ws_extra_change,
        ws_extra_house,
        ws_extra_clear,
        ws_extra_again,
        ws_edit_line,
        ws_set_photo,
        ws_ingredients,
        ws_add_line,
        ws_make_usual,
        ws_remove_line,
        ws_ignore_missing,
        ws_review,
        ws_learn_size,
        ws_import,
        ws_export,
    ):
        websocket_api.async_register_command(hass, command)
