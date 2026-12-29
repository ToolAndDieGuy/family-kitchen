"""The pages, in a real browser: planning by hand, prices, Half and Double, leftovers, cooking, brands and settings.

Screenshots go to FAMILY_KITCHEN_SHOTS, if that is set. FAMILY_KITCHEN_CHROME names the browser to use.
"""

from __future__ import annotations

import asyncio
from datetime import date
import json
import os
from pathlib import Path
from typing import Any

import aiohttp
from house import CLIENT, URL, House, K, Report
import made_up
from playwright.async_api import Page, async_playwright

check = Report()
SHOTS = os.environ.get("FAMILY_KITCHEN_SHOTS")
TODAY = date.today()
WEEK = made_up.week_of(TODAY).isoformat()
D = "family-kitchen-app-dinners"
G = "family-kitchen-app-groceries"


async def shot(page: Page, name: str) -> None:
    """Keep a picture, when asked to."""
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=f"{SHOTS}/{name}.png")


async def main() -> None:
    """Run everything."""
    async with aiohttp.ClientSession() as session, async_playwright() as player:
        house = House(session)
        alex = await house.socket("alex")
        browser = await player.chromium.launch(executable_path=os.environ.get("FAMILY_KITCHEN_CHROME"), args=["--no-sandbox"])
        errors: list[str] = []

        async def page_for(user: str, wide: int, tall: int, touch: bool = False, dark: bool = False) -> Page:
            context = await browser.new_context(viewport={"width": wide, "height": tall}, has_touch=touch, color_scheme="dark" if dark else "light")
            tokens = {**house.saved[user], "access_token": await house.access(user), "hassUrl": URL, "clientId": CLIENT, "expires": 4102444800000}
            await context.add_init_script(f"localStorage.setItem('hassTokens',{json.dumps(json.dumps(tokens))});localStorage.setItem('dockedSidebar','\"always_hidden\"')")
            page = await context.new_page()
            page.set_default_timeout(10000)
            page.on("pageerror", lambda err: errors.append(str(err)))
            return page

        async def tab(page: Page, name: str, there: str) -> None:
            await page.goto(f"{URL}/family_kitchen/{name}")
            await page.wait_for_selector(there, timeout=60000)
            await page.wait_for_timeout(700)

        async def meals() -> dict[str, Any]:
            return {row["id"]: row for row in (await alex(K + "export"))["result"]["meals"]}

        async def item(key: str) -> dict[str, Any]:
            return next(row for row in (await alex(K + "pantry"))["result"] if row["id"] == key)

        await house.fresh(alex)
        page = await page_for("alex", 1500, 950)
        await tab(page, "dinners", D + " .day")
        check("without prices there's no total", await page.locator(D + " .tally").count() == 0)
        await tab(page, "groceries", G + " .item")
        check("and Groceries says how to get them", await page.get_by_text("No prices yet.").count() == 1)

        def sold(brand: str, product: str, size: str, price: float, **extra: Any) -> dict[str, Any]:
            return {"brand": brand, "product": product, "size": size, "price": price, **extra}

        # Butter and salt are always in the house, so only their price is known, not needed.
        shelf = {
            "Penne": ("16 oz", 1.29), "Crushed tomatoes": ("28 oz", 1.79), "Baby spinach": ("5 oz", 2.49), "Garlic": ("each", 0.69), "Heavy cream": ("16 fl oz", 3.19), "Bell peppers": ("3 ct", 3.99),
            "Long-grain rice": ("2 lb", 2.19), "Ground beef": ("1 lb", 5.49), "Black beans": ("15 oz", 0.89), "Butter": ("16 oz", 4.29),
        }  # fmt: skip
        stock = [
            *({"ingredient": name, "products": [sold("Meijer", f"Meijer {name}", size, price)]} for name, (size, price) in shelf.items()),
            {"ingredient": "Cheddar, shredded", "products": [sold("Meijer", "Meijer Shredded Cheddar", "8 oz", 2.49), sold("Meijer", "Meijer Shredded Cheddar", "16 oz", 4.29)]},
            {"ingredient": "Chicken thighs", "products": [sold("Meijer", "Meijer Chicken Thighs", "about 2 lb", 2.99, by_weight=True)]},
        ]  # fmt: skip
        await house.call("record_store_research", store="Meijer, Testville", ingredients=stock)

        print("\n# Dinners")
        await tab(page, "dinners", D + " .tally")
        total = lambda: page.locator(D + " .tally b").inner_text()  # noqa: E731
        first = float((await total())[1:])
        check("the week has a total", first > 15, first)
        await shot(page, "dinners")
        idea = page.locator(f'{D} [data-drag="idea-chili"]').first
        words = await idea.inner_text()
        check("an idea says what it adds", "adds $" in words, words)

        async def middle(place: Any) -> tuple[float, float]:
            box = await place.bounding_box()
            return box["x"] + box["width"] / 2, box["y"] + min(box["height"] / 2, 60)

        day = next(row["day"] for row in (await meals()).values() if row["id"] == "idea-chili")
        x, y = await middle(idea)
        to_x, to_y = await middle(page.locator(f'{D} .day[data-drop="{day}"] .spot'))
        await page.mouse.move(x, y)
        await page.mouse.down()
        await page.mouse.move(x + 8, y - 8, steps=3)
        await page.mouse.move(to_x, to_y, steps=8)
        await page.wait_for_timeout(500)
        label = await page.locator(D + " #ghost").inner_text()
        check("the label shows what the day would cost", "more this week" in label, label)
        await shot(page, "dragging")
        await page.mouse.up()
        await page.wait_for_timeout(700)
        second = float((await total())[1:])
        check("the total follows", second > first and (await meals())["idea-chili"]["slot"] == "Confirmed", (first, second))
        check("and says by how much", f"${second - first:.2f} more" in await page.locator(D + " .tally").inner_text(), await page.locator(D + " .tally").inner_text())
        check("as much as the idea said", f"adds ${second - first:.2f}" in words, words)
        await page.get_by_role("button", name="Undo").click()
        await page.wait_for_timeout(600)
        check("undo brings it back", float((await total())[1:]) == first)

        print("\n# Half, Whole and Double")
        await page.locator(f'{D} [data-drag="bake"]').first.click()
        await page.wait_for_selector(D + " .much")
        sizes = await page.locator(D + " .much .btn").all_inner_texts()
        check("Half, Whole and Double, with what each does", [text.split("\n")[0] for text in sizes] == ["Half", "Whole", "Double"] and "less" in sizes[0] and "more" in sizes[2], sizes)
        check("Whole is on", await page.locator(D + " .much .on b").inner_text() == "Whole")
        check("the food's cost is there", await page.get_by_text("The food costs about").count() == 1)
        check("leftovers are offered", await page.get_by_text("you eat about 2.5, so there's enough for 2 more dinners").count() == 1)
        await shot(page, "half-whole-double")
        await page.locator(D + " .much .btn").first.click()
        await page.wait_for_timeout(900)
        check("Half is kept", (await meals())["bake"]["servings"] == 4 and await page.locator(D + " .much .on b").inner_text() == "Half")
        recipe = await page.locator(D + " .two").inner_text()
        check("the ingredients read in half, the book's amount beside them", "½ lb penne" in recipe and "The recipe says 1 lb penne" in recipe, recipe[:300])
        check("and the steps say they don't", await page.get_by_text("Amounts and pan sizes in the steps are still for the whole recipe.").count() == 1)
        await page.locator(D + " .much .btn").nth(1).click()
        await page.wait_for_timeout(900)
        check("Whole goes back to the recipe", (await meals())["bake"]["servings"] is None)
        spare = page.locator(f'{D} [data-do="spare"]')
        if await spare.count():
            await spare.click()
            await page.wait_for_timeout(900)
            check("a leftovers night is planned, by name", any(row["title"] == "Leftovers: Penne and Spinach Bake" for row in (await meals()).values()))

        print("\n# Cooking")
        await page.get_by_role("button", name="Cook it", exact=True).click()
        await page.wait_for_selector(D + " .stove")
        check("one step at a time", await page.locator(D + " .txt").inner_text() == made_up.STEPS[0] and await page.get_by_text("Step 1 of 3").count() == 1)
        await page.get_by_role("button", name="Next step").click()
        await page.wait_for_timeout(300)
        lit = await page.locator(D + " .food .now").all_inner_texts()
        check("the step's ingredients stand out", lit == ["3 cloves garlic, minced"], lit)
        await shot(page, "cooking")
        await page.keyboard.press("ArrowRight")
        await page.wait_for_timeout(300)
        check("arrow keys work, and the part is named", await page.get_by_text("To finish, step 3 of 3").count() == 1)
        await page.get_by_role("button", name="We cooked it").click()
        await page.get_by_role("button", name="Make again").click()
        await page.wait_for_timeout(500)
        done = (await meals())["bake"]
        check("cooked and rated from the last step", done["cooked"] and done["rating"] == "Make again", done)
        check("and the screen is let go", await page.locator(D + " dialog[open]").count() == 0)
        await house.fresh(alex)

        print("\n# Groceries and brands")
        await house.call("record_store_research", store="Meijer, Testville", ingredients=[{"ingredient": "Cheddar, shredded", "products": [sold("Meijer", "Meijer Shredded Cheddar", "8 oz", 2.49), sold("Meijer", "Meijer Shredded Cheddar", "16 oz", 4.29)]}])
        await tab(page, "groceries", G + " .tally")
        row = page.locator(G + " .item", has_text="Cheddar, shredded")
        check("a line has its price", "$4.29" in await row.inner_text(), await row.inner_text())
        await row.locator(".what").click()
        await page.wait_for_timeout(300)
        check("and why that size", "Cheaper than 2 × 8 oz ($4.98)." in await row.inner_text(), await row.inner_text())
        await shot(page, "groceries")
        await row.get_by_role("button", name="Brand, sizes and price").click()
        await page.wait_for_selector(G + " .brands")
        await page.get_by_role("button", name="Brand name").click()
        await page.wait_for_timeout(700)
        check("Brand name asks Duet to look", (await item("cheddar"))["brand_to_choose"] and await page.get_by_text("Duet will look for name brands the next time").count() == 1)
        await house.call("record_store_research", store="Meijer, Testville", ingredients=[{"ingredient": "Cheddar, shredded", "products": [sold("Tillamook", "Tillamook Farmstyle Cheddar", "12 oz", 5.49), sold("Kraft", "Kraft Sharp Cheddar", "8 oz", 3.29)]}])
        await page.wait_for_timeout(900)
        check("what it finds shows up by itself", await page.get_by_text("These are the brands Duet found.").count() == 1)
        await shot(page, "brands")
        await page.get_by_role("button", name="Tillamook").click()
        await page.wait_for_timeout(700)
        check("choosing one keeps it", (await item("cheddar"))["brand"] == "Tillamook" and not (await item("cheddar")).get("brand_to_choose"))
        await page.get_by_role("button", name="Close").click()
        check("the list names it", "Tillamook" in await row.inner_text(), await row.inner_text())

        print("\n# Ingredients")
        await tab(page, "ingredients", "family-kitchen-panel table")
        waiting = page.get_by_role("button", name="No price")
        check("how many have no price", await waiting.count() == 1, await page.locator("family-kitchen-panel #filters").inner_text())
        await waiting.click()
        await page.wait_for_timeout(300)
        check("and only those", await page.locator("family-kitchen-panel tbody tr", has_text="Cheddar").count() == 0)
        await page.get_by_role("button", name="Clear", exact=True).click()
        await page.locator('family-kitchen-panel [data-key="pasta:costs"]').click()
        await page.locator('family-kitchen-panel [data-set="ownprice"]').fill("1.50")
        await page.keyboard.press("Tab")
        await page.wait_for_timeout(700)
        check("a price typed by hand counts, with today's date", (await item("pasta"))["costs"] == 1.5 and (await item("pasta"))["costs_at"] == TODAY.isoformat(), await item("pasta"))
        await page.get_by_role("button", name="Close").click()
        await shot(page, "ingredients")

        print("\n# Settings")
        await page.get_by_role("button", name="Kitchen settings").click()
        await page.locator('family-kitchen-panel [data-k="servings"]').fill("4")
        await page.keyboard.press("Tab")
        await page.wait_for_timeout(600)
        check("how much you eat is kept", (await alex(K + "export"))["result"]["settings"]["servings"] == 4)
        await shot(page, "settings")
        text = f"date,store,ingredient,brand,product,size,price\n{TODAY},Meijer,Garlic,Meijer,Garlic,each,0.69\n{TODAY},Meijer,Moon dust,Meijer,x,1 oz,1\n"
        await page.locator("family-kitchen-panel [data-prices]").set_input_files({"name": "meijer-research.csv", "mimeType": "text/csv", "buffer": text.encode()})
        await page.get_by_role("heading", name="1 price loaded").wait_for()
        check("Duet's file loads, and says what it left out", await page.get_by_text("No ingredient is called “Moon dust”").count() == 1)
        await page.get_by_role("button", name="Close").click()

        print("\n# Recipes")
        await house.call("record_store_research", store="Meijer, Testville", ingredients=stock)
        await tab(page, "recipes", "family-kitchen-panel table")
        check("recipes show what they cost", "$" in await page.locator("family-kitchen-panel tbody tr", has_text="Penne and Spinach Bake").inner_text())
        await tab(page, "recipes/bake", "family-kitchen-panel .rec")
        check("and so does a recipe", await page.get_by_text("a serving").count() >= 1)
        await shot(page, "recipe")

        print("\n# Other screens")
        for name, user, wide, tall, touch, dark in (("phone", "sam", 390, 844, True, True), ("wall", "sam", 1920, 1080, True, False)):
            other = await page_for(user, wide, tall, touch, dark)
            for where, there in (("dinners", D + " .day"), ("groceries", G + " .item"), ("recipes", "family-kitchen-panel #list > *"), ("ingredients", "family-kitchen-panel table")):
                await tab(other, where, there)
                spill = await other.evaluate("document.documentElement.scrollWidth - innerWidth")
                check(f"{where} fits a {name}", spill <= 0, spill)
                await shot(other, f"{name}-{where}")
            await tab(other, "dinners", D + " .day")
            await other.locator(f'{D} [data-drag="bake"]').first.click()
            await other.wait_for_selector(D + " .much")
            await shot(other, f"{name}-dinner")
            await other.get_by_role("button", name="Cook it", exact=True).click()
            await other.wait_for_selector(D + " .stove")
            await other.get_by_role("button", name="Next step").click()
            await other.wait_for_timeout(400)
            foot = await other.locator(D + " .stove footer").bounding_box()
            check(f"the cook view fits a {name}", foot and foot["y"] + foot["height"] <= tall + 1, foot)
            await shot(other, f"{name}-cooking")
        check("no errors on any page", not errors, errors[:3])
        await browser.close()
        await house.fresh(alex)
    check.done()


asyncio.run(main())
