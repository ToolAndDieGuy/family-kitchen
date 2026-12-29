"""Actions for automations, scripts and phone notifications."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
import voluptuous as vol

from . import rules
from .const import DOMAIN
from .rules import Data
from .store import Kitchen, KitchenError

WHICH = {vol.Optional("date"): cv.date, vol.Optional("dinner"): vol.All(cv.string, vol.Length(max=64))}
MARK_COOKED = vol.Schema({**WHICH, vol.Optional("cooked", default=True): cv.boolean, vol.Optional("rating"): vol.In(rules.RATINGS)})
CARRY_OVER = vol.Schema(WHICH)


def _kitchen(hass: HomeAssistant) -> Kitchen:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data.kitchen
    raise ServiceValidationError("Family Kitchen isn't running.")


def _dinners(kitchen: Kitchen, call: ServiceCall) -> list[Data]:
    """The dinner that is meant, or every picked dinner of the day."""
    if key := call.data.get("dinner"):
        if (meal := kitchen.data["meals"].get(key)) is None or meal["slot"] not in (rules.CONFIRMED, rules.CARRY):
            raise ServiceValidationError("That dinner is no longer on the plan.")
        return [meal]
    day = call.data["date"].isoformat() if "date" in call.data else kitchen.today()
    if not (found := [meal for meal in rules.dinners_on(kitchen.data, day) if meal["type"] != rules.LEFTOVERS]):
        raise ServiceValidationError(f"No dinner is picked for {day}.")
    return found


@callback
def async_register(hass: HomeAssistant) -> None:
    """Add the actions."""

    async def mark_cooked(call: ServiceCall) -> None:
        kitchen = _kitchen(hass)
        try:
            for meal in _dinners(kitchen, call):
                if bool(meal.get("cooked")) != call.data["cooked"]:
                    kitchen.meal(meal["id"], "cooked", call.data["cooked"])
                if "rating" in call.data:
                    kitchen.meal(meal["id"], "rate", call.data["rating"])
        except KitchenError as err:
            raise ServiceValidationError(str(err)) from err

    async def carry_over(call: ServiceCall) -> None:
        kitchen = _kitchen(hass)
        try:
            for meal in _dinners(kitchen, call):
                if meal["slot"] == rules.CARRY:
                    continue
                if meal["week"] != kitchen.data["shopping_week"]:
                    raise ServiceValidationError("That dinner's week is over. Pick it again on the Dinners page.")
                kitchen.meal(meal["id"], "carry_over")
        except KitchenError as err:
            raise ServiceValidationError(str(err)) from err

    hass.services.async_register(DOMAIN, "mark_cooked", mark_cooked, MARK_COOKED)
    hass.services.async_register(DOMAIN, "carry_over", carry_over, CARRY_OVER)
