"""Sizes, brands, prices, Half and Double, the entities and the actions, against a real Home Assistant."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta

import aiohttp
from house import House, K, Report, Socket
import made_up

check = Report()
TODAY = date.today()
WEEK = made_up.week_of(TODAY).isoformat()
SAID = {"asked_by": "Alex", "their_words": "yes, do that"}


async def look(alex: Socket) -> dict:
    """What the pages show now."""
    await alex(K + "recipe", recipe="bake")
    return alex.events[-1]


def line(view: dict, name: str) -> dict:
    """One line of the list."""
    return next(row for row in view["list"]["buy"] if row["name"] == name)


async def main() -> None:
    """Run everything."""
    async with aiohttp.ClientSession() as session:
        house = House(session)
        alex, sam = await house.socket("alex"), await house.socket("sam")
        check("the made-up kitchen loads", (await house.fresh(alex)) == {"recipes": 6, "ingredients": 16, "meals": 7})
        await alex(K + "subscribe", week=WEEK)

        print("\n# What Duet is offered")
        names = {tool["name"] for tool in await house.tools()}
        check("the three new tools are there", {"get_research_queue", "record_store_research", "set_brand"} <= names, names)
        queue = await house.call("get_research_queue")
        check("the queue starts with what's on this week's list", all(row["on_a_list_now"] for row in queue["queue"][:6]) and queue["still_to_do"] == 16, queue)
        check("the week has no known cost yet", (await look(alex))["list"]["money"]["priced"] == 0)

        await house.call("add_recipe", name="Saffron Broth", servings=4, new_items=[{"name": "Saffron", "aisle": "Spices & baking", "unit": "tsp", "package": "0.03 oz jar", "package_holds": 1}], ingredients=[{"wording": "1 tsp saffron", "item": "Saffron", "qty": 1}])
        rows = (await house.call("get_research_queue"))["queue"]
        at = next(index for index, row in enumerate(rows) if row["ingredient"] == "Saffron")
        check("an ingredient from a new recipe goes before the old ones", rows[at]["why"] == "new ingredient" and all(row["on_a_list_now"] for row in rows[:at]) and not any(row["on_a_list_now"] for row in rows[at:]) and at < len(rows) - 1, rows)
        await house.call("record_store_research", store="Meijer, Testville", ingredients=[{"ingredient": "Saffron", "products": [{"brand": "Meijer", "product": "Saffron", "size": "0.03 oz jar", "price": 9.99}]}])
        check("once looked up, it waits its 30 days like the rest", "Saffron" not in [row["ingredient"] for row in (await house.call("get_research_queue"))["queue"]])
        await house.fresh(alex)

        print("\n# Prices")

        def sold(size: str, price: float, product: str = "Meijer Shredded Cheddar", brand: str = "Meijer", **extra: object) -> dict:
            return {"brand": brand, "product": product, "size": size, "price": price, **extra}

        told = await house.call("record_store_research", store="Meijer, Testville", ingredients=[
            {"ingredient": "Cheddar, shredded", "products": [sold("8 oz", 2.49), sold("16 oz", 4.29), sold("32 oz", 7.99, sale_price=6.99, needs_coupon=True)]},
            {"ingredient": "Chicken thighs", "products": [sold("about 2.5 lb", 2.99, "Meijer Chicken Thighs", by_weight=True)]},
            {"ingredient": "Penne", "products": [sold("16 oz", 1.29, "Meijer Penne")]},
            {"ingredient": "Parmesan, grated", "not_found": True},
        ])  # fmt: skip
        check("it says what it understood", told.get("date") == TODAY.isoformat() and told["understood"][0]["products"][0]["holds"] == "8 oz", told)
        check("chicken by the pound costs its weight", told["understood"][1]["products"][0]["one_costs"] == 7.48, told)
        view = await look(alex)
        cheddar = line(view, "Cheddar, shredded")
        check("the cheapest packages are chosen", cheddar["package"] == "16 oz" and cheddar["packages"] == 1 and cheddar["cost"] == 4.29, cheddar)
        check("the total is what the lines come to", view["list"]["money"]["total"] == round(4.29 + 7.48 + 1.29, 2), view["list"]["money"])
        check("the rest is named as unpriced", "Crushed tomatoes" in view["list"]["money"]["unpriced"], view["list"]["money"])
        check("something not found leaves the queue", "Parmesan, grated" not in [row["ingredient"] for row in (await house.call("get_research_queue"))["queue"]])
        for label, wrong in (
            ("an unknown ingredient", [{"ingredient": "Unicorn", "not_found": True}]),
            ("found and not found at once", [{"ingredient": "Penne", "not_found": True, "products": [sold("16 oz", 1)]}]),
            ("a price of nothing", [{"ingredient": "Penne", "products": [sold("16 oz", 0)]}]),
        ):
            check(f"{label} is refused", "refused" in await house.call("record_store_research", store="x", ingredients=wrong))
        again = await house.call("record_store_research", store="Meijer, Testville", ingredients=[{"ingredient": "Penne", "products": [sold("16 oz", 1.99, "Meijer Penne")]}])
        check("a big move is pointed out", again["moved_more_than_15_percent"] == ["Penne: Meijer Penne (16 oz): $1.29 → $1.99"], again)
        unread = await house.call("record_store_research", store="Meijer, Testville", ingredients=[{"ingredient": "Yellow onions", "products": [sold("family pack", 3.0, "Onions")]}])
        check("a size that can't be read is asked about", len(unread["size_not_understood"]) == 1, unread)

        check("and again in the next queue", [row["ingredient"] for row in (await house.call("get_research_queue"))["sizes_not_understood"]] == ["Yellow onions"])
        await house.call("record_store_research", store="Meijer, Testville", ingredients=[{"ingredient": "Yellow onions", "products": [sold("3 lb", 3.0, "Onions")]}])
        check("a clearer size settles it", "sizes_not_understood" not in await house.call("get_research_queue"))
        loose = await house.call("record_store_research", store="Meijer, Testville", ingredients=[{"ingredient": "Garlic", "products": [sold("each", 0.89, "Garlic, large", "Non-Branded"), sold("1 lb", 3.29, "Garlic, 1 lb", "Non-Branded")]}])
        check("loose garlic is read, and an estimate says so", [row["holds"] for row in loose["understood"][0]["products"]] == ["10 clove", "about 80 clove"], loose)
        check("and leaves the queue", "Garlic" not in [row["ingredient"] for row in (await house.call("get_research_queue"))["queue"]])
        check("and is priced on the list", line(await look(alex), "Garlic")["cost"] is not None)

        print("\n# The approved list")
        view = await look(alex)
        check("Alex approves", (await alex(K + "approve", week=WEEK, fingerprint=view["list"]["fingerprint"]))["success"])
        await house.call("record_store_research", store="Meijer, Testville", ingredients=[{"ingredient": "Cheddar, shredded", "products": [sold("8 oz", 1.00), sold("16 oz", 4.29), sold("32 oz", 7.99)]}])
        view = await look(alex)
        check("new prices leave it approved", view["approval"]["changes"] == [] and line(view, "Cheddar, shredded")["package"] == "16 oz", view["approval"]["changes"])
        got = await house.call("get_shopping_list")
        check("Duet is told which product", next(row for row in got["buy"] if row["item"] == "Cheddar, shredded")["products"] == [{"brand": "Meijer", "product": "Meijer Shredded Cheddar", "size": "16 oz", "count": 1}], got)
        cart = await house.call("report_cart", items=[{"item": row["item"], "product": row["item"], "size": row["package"], "count": row["packages"], "price": 2.0} for row in got["buy"]])
        view = await look(alex)
        check("a cart's prices are kept", view["cart"]["total"] > 0 and view["cart"]["without_price"] == 0 and line(view, "Crushed tomatoes")["cost"] is not None, cart)

        rows = [{"item": row["item"], "product": row["item"], "size": row["package"], "count": row["packages"], "price": 2.0} for row in got["buy"]]
        spinach = next(row for row in rows if row["item"] == "Baby spinach")
        spinach["sale_price"] = 0.5
        await house.call("report_cart", items=rows)
        after = await look(alex)
        check("a sale lowers the cart, not next week's estimate", round(view["cart"]["total"] - after["cart"]["total"], 2) == 1.5 * spinach["count"] and line(after, "Baby spinach")["cost"] == 2.0 * spinach["count"], after["cart"]["total"])

        print("\n# Brands")
        check("only on someone's word", "refused" in await house.call("set_brand", ingredient="Butter", brand="Kerrygold"))
        asked = await house.call("set_brand", ingredient="Cheddar, shredded", find_brands=True, **SAID)
        queue = await house.call("get_research_queue", limit=1)
        check("asking for name brands puts it first", asked["saved"] and queue["queue"][0]["ingredient"] == "Cheddar, shredded" and queue["queue"][0]["why"] == "brands wanted", queue)
        await house.call("record_store_research", store="Meijer, Testville", ingredients=[{"ingredient": "Cheddar, shredded", "products": [sold("12 oz", 5.49, "Tillamook Farmstyle Cheddar", "Tillamook"), sold("8 oz", 3.29, "Kraft Cheddar", "Kraft")]}])
        state = await house.states()
        check("one brand is waiting for the family", state["sensor.family_kitchen_brands_to_choose"]["state"] == "1", state["sensor.family_kitchen_brands_to_choose"])
        check("Sam chooses", (await sam(K + "set_brand", ingredient="cheddar", brand="tillamook"))["success"])
        view = await look(alex)
        check("the list uses it, as the store prints it", line(view, "Cheddar, shredded")["brand"] == "Tillamook" and line(view, "Cheddar, shredded")["package"] == "12 oz", line(view, "Cheddar, shredded"))
        check("and has to be approved again", len(view["approval"]["changes"]) == 1, view["approval"]["changes"])
        await alex(K + "set_brand", ingredient="cheddar", brand=None)
        check("back to the store's brand", line(await look(alex), "Cheddar, shredded")["brand"] == "Meijer")
        await alex(K + "edit_ingredient", ingredient="cheddar", changes={"package": "5 oz bag", "package_size": 5})
        row = line(await look(alex), "Cheddar, shredded")
        check("a size set by hand wins", row["package"] == "5 oz bag" and row["packages"] == 3, row)
        await alex(K + "edit_ingredient", ingredient="cheddar", changes={"pinned": False})
        check("until it's let go", line(await look(alex), "Cheddar, shredded").get("products"))

        print("\n# Duet's own files")
        text = f"date researched,store,ingredient,brand,product,size,regular price\n{TODAY},Meijer,Baby spinach,Meijer,Meijer Spinach,10 oz,3.49\n{TODAY},Meijer,Moon dust,Meijer,x,1 oz,1\n"
        loaded = (await alex(K + "load_research", text=text))["result"]
        check("a price file loads, and says what it skipped", loaded["rows"] == 1 and len(loaded["skipped"]) == 1, loaded)
        check("Sam can't load files", not (await sam(K + "load_research", text=text))["success"])
        check("nonsense is refused", not (await alex(K + "load_research", text="hello"))["success"])

        print("\n# Half, Whole and Double")
        view = await look(alex)
        tried = (await alex(K + "try_out", week=WEEK, meal="bake"))["result"]
        half = next(row for row in tried["batches"] if row["name"] == "Half")
        check("trying it changes nothing", (await look(alex))["list"]["fingerprint"] == view["list"]["fingerprint"])
        check("half of the bake costs less or the same", half["cost"] <= 0 and half["packages"] <= 0, tried)
        idea = next(row for row in view["meals"] if row["id"] == "idea-chili")
        check("an idea says what it adds", idea["adds"] is not None and idea["cost"] is not None, idea)
        day = next(name for name in made_up.DAYS if name == idea["day"])
        await alex(K + "place", week=WEEK, meal="idea-chili", day=day)
        after = await look(alex)
        check("and that is what it adds", round(after["list"]["money"]["total"] - view["list"]["money"]["total"], 2) == idea["adds"], (idea["adds"], after["list"]["money"]["total"], view["list"]["money"]["total"]))
        await alex(K + "meal", meal="bake", action="servings", value=4)
        check("half is half the food", line(await look(alex), "Penne")["need"] == 8)
        scaled = (await alex(K + "recipe", recipe="bake", batches=0.5))["result"]
        check("the recipe reads in half", scaled["scaled"][0] == "½ lb penne" and scaled["written"][0] == "1 lb penne", scaled["scaled"])

        print("\n# Leftovers")
        taken = {row["day"] for row in (await look(alex))["meals"]}
        free = next(name for name in made_up.DAYS if name not in taken)
        await alex(K + "place", week=WEEK, day=free, leftovers_of="bake")
        row = next(row for row in (await look(alex))["meals"] if row["day"] == free)
        check("a leftovers night says whose", row["title"] == "Leftovers: Penne and Spinach Bake", row)
        await alex(K + "meal", meal="bake", action="put_back")
        check("and forgets when that dinner goes", [row["title"] for row in (await look(alex))["meals"] if row["day"] == free] == ["Leftovers"])

        print("\n# Home Assistant")
        await house.fresh(alex)
        state = await house.states()
        tonight, tomorrow = state["sensor.family_kitchen_dinner_tonight"], state["sensor.family_kitchen_dinner_tomorrow"]
        check("tonight", tonight["state"] == "Creamy Chicken Skillet" and tonight["attributes"]["dinners"][0]["minutes"] == 35, tonight)
        check("tomorrow, and what to thaw", tomorrow["state"] == "Stuffed Peppers" and tomorrow["attributes"]["thaw"] == ["Ground venison, 1 lb"], tomorrow)
        start = datetime.fromisoformat(state["sensor.family_kitchen_start_dinner_by"]["state"]).astimezone()
        check("start by 5:25 for a 35 minute dinner at 6", tonight["attributes"]["start_by"][11:16] == "17:25", (start, tonight["attributes"]))
        check("groceries as a to-do list", int(state["todo.family_kitchen_groceries"]["state"]) == len((await look(alex))["list"]["buy"]), state["todo.family_kitchen_groceries"])
        check("the next dinner on the calendar", state["calendar.family_kitchen_dinners"]["attributes"]["message"] in ("Creamy Chicken Skillet", "Stuffed Peppers"), state["calendar.family_kitchen_dinners"])
        check("nothing priced has no cost", state["sensor.family_kitchen_groceries_this_week"]["state"] == "unknown", state["sensor.family_kitchen_groceries_this_week"])
        code, _ = await house.action("mark_cooked", dinner="tonight", rating="Make again")
        await asyncio.sleep(0.3)
        state = await house.states()
        row = state["sensor.family_kitchen_dinner_tonight"]["attributes"]["dinners"][0]
        check("cooked and rated by an action", code == 200 and row["cooked"] and row["rating"] == "Make again", row)
        check("and it's announced", state["event.family_kitchen_activity"]["attributes"]["event_type"] == "dinner_cooked" and state["event.family_kitchen_activity"]["attributes"]["dinner"] == "Creamy Chicken Skillet", state["event.family_kitchen_activity"])
        check("no time to start once it's cooked", state["sensor.family_kitchen_start_dinner_by"]["state"] == "unknown")
        await house.action("mark_cooked", cooked=False)
        code, _ = await house.action("carry_over", date=TODAY.isoformat())
        check("moved to next week by an action", code == 200 and next(row for row in (await look(alex))["meals"] if row["id"] == "tonight")["slot"] == "Carry over")
        check("tonight is empty then", (await house.states())["sensor.family_kitchen_dinner_tonight"]["state"] == "Nothing planned")
        code, text = await house.action("mark_cooked", date=(TODAY - timedelta(days=60)).isoformat())
        check("a day without a dinner is refused", code != 200, (code, text))
        code, text = await house.action("mark_cooked", dinner="nope")
        check("a dinner that isn't there is refused", code != 200, (code, text))
        await alex(K + "settings", changes={"dinner_time": "19:30"})
        check("another dinner time", (await house.states())["sensor.family_kitchen_dinner_tomorrow"]["attributes"]["start_by"][11:16] == "18:15")
        check("a time that isn't one is refused", not (await alex(K + "settings", changes={"dinner_time": "25:00"}))["success"])

        print("\n# Nothing is announced that was undone")
        before = (await house.states())["event.family_kitchen_activity"]["state"]
        refused = await house.call("change_dinners", changes=[{"do": "pick", "day": idea["day"], "recipe": "Black Bean Rice Bowls"}, {"do": "pick", "day": "Mon", "recipe": "Nothing like it"}], **SAID)
        await asyncio.sleep(0.3)
        check("a change that failed halfway says nothing", "refused" in refused and (await house.states())["event.family_kitchen_activity"]["state"] == before)

        print("\n# Saved and loaded")
        await alex(K + "set_brand", ingredient="cheddar", brand="Kraft")
        saved = (await alex(K + "export"))["result"]
        check("a saved copy has the brand and settings", next(row for row in saved["ingredients"] if row["id"] == "cheddar")["brand"] == "Kraft" and saved["settings"]["dinner_time"] == "19:30", saved.get("settings"))
        check("and loads again", (await alex(K + "import", file=saved, replace=True))["success"])
        await house.fresh(alex)
    check.done()


asyncio.run(main())
