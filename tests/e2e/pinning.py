"""Pinning a recipe on a phone: it comes back after a fresh start, and the screen stays on, with and without https.

Browsers count localhost as safe, like https. The house's plain address isn't, like http://10.0.0.5:8123 at home.
FAMILY_KITCHEN_PLAIN names that address, if the first one this computer has doesn't fit.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import socket
from typing import Any

import aiohttp
from house import CLIENT, URL, House, K, Report
import made_up
from playwright.async_api import Page, async_playwright

check = Report()
SHOTS = os.environ.get("FAMILY_KITCHEN_SHOTS")
P = "family-kitchen-panel"
D = "family-kitchen-app-dinners"
SCREEN = "(() => { const s = window.familyKitchenPin.screenOn; return { state: s.state, lock: !!s.lock && !s.lock.released, playing: !!s.video && !s.video.paused, sound: !!s.video && !s.video.muted, loop: !!s.video?.loop }; })()"


def plain() -> str:
    """This computer's address, which a browser doesn't count as safe."""
    if given := os.environ.get("FAMILY_KITCHEN_PLAIN"):
        return given
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))
        return f"http://{probe.getsockname()[0]}:8123"


async def main() -> None:
    """Run everything."""
    async with aiohttp.ClientSession() as session, async_playwright() as player:
        house = House(session)
        alex = await house.socket("alex")
        await house.fresh(alex)
        browser = await player.chromium.launch(
            executable_path=os.environ.get("FAMILY_KITCHEN_CHROME"), args=["--no-sandbox", "--no-proxy-server"]
        )
        errors: list[str] = []

        async def phone(url: str) -> Page:
            context = await browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
            tokens = {
                **house.saved["alex"],
                "access_token": await house.access("alex"),
                "hassUrl": url,
                "clientId": CLIENT,
                "expires": 4102444800000,
            }
            await context.add_init_script(f"localStorage.setItem('hassTokens',{json.dumps(json.dumps(tokens))})")
            page = await context.new_page()
            page.set_default_timeout(20000)
            page.on("pageerror", lambda err: errors.append(str(err)))
            return page

        async def shot(page: Page, name: str) -> None:
            if SHOTS:
                Path(SHOTS).mkdir(parents=True, exist_ok=True)
                await page.screenshot(path=f"{SHOTS}/{name}.png")

        async def screen(page: Page) -> dict[str, Any]:
            await page.wait_for_timeout(500)
            return await page.evaluate(SCREEN)

        async def path(page: Page) -> str:
            return await page.evaluate("location.pathname")

        for name, url in (("https", URL), ("plain http", plain())):
            print(f"\n# {name}")
            page = await phone(url)
            await page.goto(f"{url}/family_kitchen/recipes/bake")
            await page.wait_for_selector(f"{P} .rec")
            check("the browser sees it that way", await page.evaluate("isSecureContext") == (name == "https"))
            check("nothing is held before", (await screen(page))["state"] == "off")
            await page.locator(P).get_by_role("button", name="Pin", exact=True).click()
            await page.get_by_text("and the screen stays on").wait_for()
            on = await screen(page)
            check(
                "the screen is held",
                on["state"] == "on" and (on["lock"] if name == "https" else on["playing"] and on["sound"] and not on["loop"]),
                on,
            )
            await shot(page, f"pinned-{name.replace(' ', '-')}")
            await page.goto(url)
            await page.wait_for_selector(f"{P} .rec")
            check("a fresh start on the first page goes back to it", await path(page) == "/family_kitchen/recipes/bake", await path(page))
            await page.wait_for_timeout(2500)
            check("and stays there", await path(page) == "/family_kitchen/recipes/bake", await path(page))
            await page.locator(f"{P} .title").tap()
            on = await screen(page)
            check("and the screen is held again, by the first touch at the latest", on["state"] == "on", on)

            print("## Cooking")
            await page.locator(P).get_by_role("button", name="Cook it", exact=True).click()
            await page.get_by_role("button", name="Next step").click()
            await page.wait_for_timeout(300)
            await shot(page, f"pinned-cooking-{name.replace(' ', '-')}")
            await page.goto(url)
            await page.wait_for_selector(f"{P} .stove")
            check("it comes back on the same step", await page.locator(f"{P} .txt").inner_text() == made_up.STEPS[1])
            # What Home Assistant does to a page while the phone is locked for five minutes, and after.
            await page.evaluate(
                f"""(() => {{ const find = (n) => {{ for (const e of n.querySelectorAll('*')) {{ if (e.localName === '{P}') return e; const f = e.shadowRoot && find(e.shadowRoot); if (f) return f; }} }}; const el = find(document), home = el.parentNode; el.remove(); home.append(el); }})()"""
            )
            await page.wait_for_timeout(500)
            check(
                "a page that was put away comes back full screen",
                await page.locator(f"{P} dialog").evaluate("(d) => d.matches(':modal') && d.getBoundingClientRect().top === 0"),
            )
            check("and still cooking", await page.locator(f"{P} .txt").inner_text() == made_up.STEPS[1])
            await page.get_by_role("button", name="Stop cooking").click()
            await page.wait_for_timeout(300)
            check(
                "stopped, the pin is for the whole recipe again",
                not await page.evaluate("JSON.parse(localStorage.family_kitchen_pin).cook"),
            )

            print("## Elsewhere")
            await page.goto(f"{url}/profile/general")
            await page.wait_for_timeout(3000)
            check("a link to another page still opens that page", (await path(page)).startswith("/profile"), await path(page))
            await page.goto(f"{url}/family_kitchen/groceries")
            await page.wait_for_selector(f"{P} #strip b")
            await shot(page, f"pinned-strip-{name.replace(' ', '-')}")
            check("the strip fits", await page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0)
            await page.locator(f"{P} #strip").get_by_role("button", name="Open").click()
            await page.wait_for_selector(f"{P} .rec")
            check("the strip opens it", await path(page) == "/family_kitchen/recipes/bake")
            await page.locator(P).get_by_role("button", name="Pinned", exact=True).click()
            on = await screen(page)
            check("unpinned, the screen is let go", on["state"] == "off" and not on["lock"] and not on["playing"], on)
            await page.goto(url)
            await page.wait_for_timeout(3000)
            check("and a fresh start is the usual one", not (await path(page)).startswith("/family_kitchen"), await path(page))
            await page.context.close()

        print("\n# A dinner from the week")
        url = URL
        page = await phone(url)
        await alex(K + "meal", meal="bake", action="servings", value=4)
        await page.goto(f"{url}/family_kitchen/dinners")
        await page.locator(f'{D} [data-drag="bake"]').first.click()
        await page.locator(D).get_by_role("button", name="Pin", exact=True).click()
        await page.get_by_text("and the screen stays on").wait_for()
        await shot(page, "pinned-dinner")
        check(
            "every button above it fits the phone",
            await page.locator(f"{D} .sheet header").evaluate(
                "(h) => [...h.children].every((x) => x.getBoundingClientRect().right <= h.getBoundingClientRect().right + 1)"
            ),
        )
        await page.goto(url)
        await page.wait_for_selector(f"{D} .sheet")
        check("comes back in the size that was planned", "½ lb penne" in await page.locator(f"{D} .two").inner_text())
        await page.locator(D).get_by_role("button", name="Cook it", exact=True).click()
        for _ in range(2):
            await page.get_by_role("button", name="Next step").click()
            await page.wait_for_timeout(200)
        await page.goto(url)
        await page.wait_for_selector(f"{D} .stove")
        check(
            "and on its step, still half",
            await page.locator(f"{D} .txt").inner_text() == made_up.STEPS[3]
            and "½ lb penne" in await page.locator(f"{D} .food").text_content(),
        )
        await page.get_by_role("button", name="We cooked it").click()
        await page.get_by_role("button", name="Make again").click()
        await page.wait_for_timeout(500)
        check(
            "cooked, it's unpinned",
            await page.evaluate("localStorage.getItem('family_kitchen_pin')") is None and (await screen(page))["state"] == "off",
        )
        await page.goto(f"{url}/family_kitchen/recipes/chili")
        await page.locator(P).get_by_role("button", name="Pin", exact=True).click()
        await page.evaluate(
            "(() => { const p = JSON.parse(localStorage.family_kitchen_pin); p.at -= 13 * 3600e3; localStorage.family_kitchen_pin = JSON.stringify(p); })()"
        )
        await page.goto(url)
        await page.wait_for_timeout(3000)
        check("a pin from yesterday has let go", not (await path(page)).startswith("/family_kitchen"), await path(page))

        print("\n# How the phone apps start")
        away = "history.pushState(null, '', '{}'); window.dispatchEvent(new CustomEvent('location-changed', {{ detail: {{ replace: false }} }}))"
        await page.goto(f"{url}/family_kitchen/recipes/chili")
        await page.locator(P).get_by_role("button", name="Pin", exact=True).click()
        await page.get_by_text("and the screen stays on").wait_for()
        await page.goto(f"{url}/?external_auth=0")
        await page.wait_for_selector(f"{P} .rec")
        for to in ("/", "/home"):
            await page.evaluate(away.format(to))
            await page.wait_for_timeout(1500)
            check(
                f"an app that goes to {to} by itself after opening is brought back",
                await path(page) == "/family_kitchen/recipes/chili",
                await path(page),
            )
        # The Android app can also go to the first view while it's put away, or right as it's opened again, on the same page.
        hide = "(v) => { for (const [k, x] of [['visibilityState', v ? 'hidden' : 'visible'], ['hidden', v]]) Object.defineProperty(document, k, { configurable: true, get: () => x }); document.dispatchEvent(new Event('visibilitychange')); }"
        for left, to in (("recipes/chili", "/"), ("recipes/chili", "/home"), ("groceries", "/")):
            for when in ("while it's away", "as it opens"):
                await page.goto(f"{url}/family_kitchen/{left}")
                await page.wait_for_selector(f"{P} .rec, {P} #strip b")
                await page.locator(f"{P} main, {P} .title, {P} #strip b").first.tap()
                await page.evaluate(hide, True)
                if when == "as it opens":
                    await page.evaluate(hide, False)
                await page.evaluate(away.format(to))
                await page.wait_for_timeout(700)
                await page.evaluate(hide, False)
                await page.wait_for_timeout(1000)
                check(f"from {left}, sent to {to} {when}: back on the recipe", await path(page) == "/family_kitchen/recipes/chili", await path(page))
        await page.goto(f"{url}/family_kitchen/recipes/chili")
        await page.wait_for_selector(f"{P} .rec")
        await page.locator(f"{P} .title").tap()
        await page.wait_for_timeout(3200)
        await page.evaluate(away.format("/home"))
        await page.evaluate(hide, True)
        await page.evaluate(hide, False)
        await page.wait_for_timeout(700)
        check("sent to /home just before it's put away: back on the recipe", await path(page) == "/family_kitchen/recipes/chili", await path(page))
        await page.goto(f"{url}/home/overview")
        await page.wait_for_timeout(2000)
        await page.evaluate(away.format("/family_kitchen/recipes/chili"))
        await page.wait_for_selector(f"{P} .rec")
        await page.evaluate(hide, True)
        await page.evaluate("history.back()")
        await page.wait_for_timeout(500)
        await page.evaluate(hide, False)
        await page.wait_for_timeout(700)
        check("sent back through its history while it's away: the same", await path(page) == "/family_kitchen/recipes/chili", await path(page))
        await page.goto(f"{url}/home/more")
        await page.wait_for_timeout(2000)
        await page.evaluate(away.format("/family_kitchen/recipes/chili"))
        await page.wait_for_selector(f"{P} .rec")
        await page.evaluate("history.back()")
        await page.wait_for_timeout(700)
        check("the phone's back button still goes back", (await path(page)).startswith("/home"), await path(page))
        await page.goto(f"{url}/family_kitchen/groceries")
        await page.wait_for_selector(f"{P} #strip b")
        await page.evaluate(hide, True)
        await page.evaluate(hide, False)
        await page.wait_for_timeout(700)
        check("a page that wasn't sent anywhere stays", await path(page) == "/family_kitchen/groceries", await path(page))
        await page.goto(url)
        await page.wait_for_selector(f"{P} .rec")
        await page.locator(f"{P} .title").tap()
        await page.evaluate(away.format("/home"))
        await page.wait_for_timeout(1500)
        check("someone who taps there stays there", await path(page) != "/family_kitchen/recipes/chili", await path(page))
        await alex("frontend/set_user_data", key="core", value={"default_panel": "history"})
        await page.goto(f"{url}/history")
        await page.wait_for_selector(f"{P} .rec")
        check("a start on a first page of your own goes back too", await path(page) == "/family_kitchen/recipes/chili")
        await page.goto(url)
        await page.wait_for_selector(f"{P} .rec")
        await page.wait_for_timeout(1500)
        check("also from the bare address", await path(page) == "/family_kitchen/recipes/chili", await path(page))
        # A dashboard of your own opens its first view when its settings arrive, which can be after the pin took over.
        await alex("lovelace/dashboards/create", url_path="first-board", title="First", mode="storage")
        await alex(
            "lovelace/config/save",
            url_path="first-board",
            config={"views": [{"path": "overview", "title": "Overview", "cards": []}, {"path": "more", "title": "More", "cards": []}]},
        )
        await alex("frontend/set_user_data", key="core", value={"default_panel": "first-board"})
        for came in ("", "/first-board"):
            await page.goto(f"{url}{came}")
            await page.wait_for_timeout(5000)
            check(
                f"a dashboard as the first page, from {came or 'the bare address'}",
                await path(page) == "/family_kitchen/recipes/chili",
                await path(page),
            )
        await page.locator(f"{P} .title").tap()
        await page.evaluate(
            "history.replaceState(null, '', '/first-board/overview'); window.dispatchEvent(new CustomEvent('location-changed', { detail: { replace: true } }))"
        )
        await page.wait_for_timeout(800)
        check("a late dashboard doesn't win, even after a touch", await path(page) == "/family_kitchen/recipes/chili", await path(page))
        await page.goto(url)
        await page.wait_for_selector(f"{P} .rec")
        await page.locator(f"{P} .title").tap()
        await page.evaluate(away.format("/first-board"))
        await page.wait_for_timeout(2500)
        check("choosing that dashboard opens it", await path(page) == "/first-board/overview", await path(page))
        await page.goto(f"{url}/first-board/more")
        await page.wait_for_timeout(3000)
        check("a link to another view of it opens that view", await path(page) == "/first-board/more", await path(page))
        await alex("frontend/set_user_data", key="core", value={})
        print("## A button on the phone's home screen that opens a dashboard, which isn't the first page")
        await page.goto(f"{url}/first-board")
        await page.wait_for_timeout(4000)
        check("the app starts there: the recipe", await path(page) == "/family_kitchen/recipes/chili", await path(page))
        for left in ("/family_kitchen/recipes/chili", "/home/overview", "/family_kitchen/groceries"):
            for when in ("before", "after"):
                await page.goto(f"{url}/profile/general")
                await page.wait_for_timeout(1200)
                await page.evaluate(away.format(left))
                await page.wait_for_timeout(700)
                await page.mouse.click(200, 5)
                await page.evaluate(hide, True)
                if when == "after":
                    await page.evaluate(hide, False)
                await page.evaluate(away.format("/first-board"))
                await page.wait_for_timeout(500)
                await page.evaluate(hide, False)
                await page.wait_for_timeout(1000)
                check(f"left on {left}, sent {when} it shows: the recipe", await path(page) == "/family_kitchen/recipes/chili", await path(page))
        await page.locator(f"{P} .title").tap()
        await page.evaluate(away.format("/first-board"))
        await page.wait_for_timeout(2000)
        check("choosing it from the menu opens it", await path(page) == "/first-board/overview", await path(page))
        await page.evaluate(hide, True)
        await page.evaluate(hide, False)
        await page.evaluate(away.format("/first-board/more"))
        await page.wait_for_timeout(1000)
        check("a link to one view opens that view", await path(page) == "/first-board/more", await path(page))
        check("no errors on any page", not errors, errors[:3])
        await browser.close()
        await house.fresh(alex)
    check.done()


asyncio.run(main())
