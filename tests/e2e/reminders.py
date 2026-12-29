"""The dinner reminders in examples/, with two pretend phones that show what would really be pushed."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import aiohttp
from aiohttp import web
from house import URL, House, K, Report
import yaml

check = Report()
FILE = Path(__file__).parents[2] / "examples" / "dinner_reminders.yaml"
PORT = 8977


async def main() -> None:
    """Run everything."""
    pushed: list[dict[str, Any]] = []

    async def push(request: web.Request) -> web.Response:
        pushed.append({"phone": request.match_info["phone"], **await request.json()})
        return web.json_response({"rateLimits": {"successful": 1, "errors": 0, "maximum": 500, "remaining": 499, "resetsAt": "2030-01-01T00:00:00.000Z"}}, status=201)

    app = web.Application()
    app.router.add_post("/{phone}", push)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", PORT).start()

    async with aiohttp.ClientSession() as session:
        house = House(session)
        alex = await house.socket("alex")
        await house.fresh(alex)

        async def post(path: str, data: Any) -> int:
            async with session.post(URL + path, headers={"Authorization": "Bearer " + await house.access("alex")}, json=data) as answer:
                if answer.status >= 400:
                    print(path, answer.status, await answer.text())
                return answer.status

        async def told(wait: float = 0.8, first: float = 8) -> list[dict[str, Any]]:
            # The first message after a start takes a moment longer. Once one is there, the rest follow at once.
            began = asyncio.get_running_loop().time()
            while not pushed and asyncio.get_running_loop().time() - began < first:
                await asyncio.sleep(0.05)
            if (took := asyncio.get_running_loop().time() - began) > 0.5 and pushed:
                print(f"     (took {took:.1f} seconds)")
            await asyncio.sleep(wait)
            out = list(pushed)
            pushed.clear()
            return out

        for name in ("First phone", "Second phone"):
            await post("/api/mobile_app/registrations", {
                "device_id": name, "app_id": "test", "app_name": "Test", "app_version": "1", "device_name": name, "manufacturer": "x", "model": "x", "os_name": "x", "os_version": "1",
                "supports_encryption": False, "app_data": {"push_token": name, "push_url": f"http://127.0.0.1:{PORT}/{name.split()[0].lower()}"},
            })  # fmt: skip
        parts = yaml.safe_load(FILE.read_text())
        for key, script in parts["script"].items():
            check(f"the script {script['alias']} is accepted", await post(f"/api/config/script/config/{key}", script) == 200)
        for automation in parts["automation"]:
            check(f"{automation['alias']} is accepted", await post(f"/api/config/automation/config/{automation['id']}", automation) == 200)
        await asyncio.sleep(1)
        async with session.get(URL + "/api/states", headers={"Authorization": "Bearer " + await house.access("alex")}) as answer:
            ids = {row["attributes"].get("id"): row for row in await answer.json() if row["entity_id"].startswith("automation.")}
        check("all four are on", [row["state"] for row in ids.values()] == ["on"] * 4, ids)

        async def run(key: str) -> list[dict[str, Any]]:
            pushed.clear()
            await post("/api/services/automation/trigger", {"entity_id": ids[key]["entity_id"], "skip_condition": True})
            return await told()

        async def tap(button: str) -> list[dict[str, Any]]:
            await post("/api/events/mobile_app_notification_action", {"action": button})
            return await told()

        async def tonight() -> dict[str, Any]:
            return next(row for row in (await alex(K + "export"))["result"]["meals"] if row["id"] == "tonight")

        print("\n# Did we cook it?")
        sent = await run("dinners_did_we_cook_it")
        check("both phones are asked", sorted(row["phone"] for row in sent) == ["first", "second"] and all(row["message"] == "Creamy Chicken Skillet" for row in sent), sent)
        first = sent[0]["data"]
        check("three buttons, and no sound", [row["title"] for row in first["actions"]] == ["Yes", "Move to next week", "No"] and first["importance"] == "low" and first["push"]["sound"] == "none", first)
        sent = await tap(first["actions"][0]["action"])
        check("Yes marks it cooked, and asks how it was", (await tonight())["cooked"] and [row["title"] for row in sent[0]["data"]["actions"]] == ["Make again", "Fine", "Skip it"], sent)
        check("in the same place on the phone", sent[0]["data"]["tag"] == first["tag"])
        sent = await tap(sent[0]["data"]["actions"][0]["action"])
        check("the rating is kept, and the message goes away on both", (await tonight())["rating"] == "Make again" and [row["message"] for row in sent] == ["clear_notification"] * 2, sent)
        check("nobody is asked again", await run("dinners_did_we_cook_it") == [])
        await house.fresh(alex)
        await tap("DINNER_NO|tonight")
        check("No leaves it as it is", not (await tonight())["cooked"] and (await tonight())["slot"] == "Confirmed")
        await tap("DINNER_NEXTWEEK|tonight")
        check("Move to next week does", (await tonight())["slot"] == "Carry over")
        check("other apps' buttons are left alone", await tap("SOMETHING_ELSE") == [])

        print("\n# The evening before")
        await house.fresh(alex)
        sent = await run("dinners_thaw")
        check("what to take out", len(sent) == 2 and sent[0]["title"] == "Tomorrow: Stuffed Peppers" and sent[0]["message"] == "Take out: Ground venison, 1 lb.", sent)
        await alex(K + "edit_recipe", recipe="stuffed", changes={"total_time": "8 hr slow cooker"})
        sent = await run("dinners_thaw")
        check("and an early start", sent and sent[0]["message"].endswith("Start it by 10:00 AM."), sent)
        await house.fresh(alex)
        await alex(K + "meal", meal="tomorrow", action="put_back")
        check("nothing to take out, nothing said", await run("dinners_thaw") == [])

        print("\n# Time to start")
        await house.fresh(alex)
        now = datetime.now()
        # The skillet takes 35 minutes, and the message comes ten minutes before that.
        ready = now.replace(second=0, microsecond=0) + timedelta(minutes=46 + (now.second > 50))
        if 7 <= now.hour < 20 and ready.date() == date.today():
            await alex(K + "settings", changes={"dinner_time": ready.strftime("%H:%M")})
            pushed.clear()
            sent = await told(3, (ready - timedelta(minutes=45) - datetime.now()).total_seconds() + 5)
            start = (ready - timedelta(minutes=35)).strftime("%-I:%M %p")
            check("it comes by itself, ten minutes ahead", len(sent) == 2 and sent[0]["title"] == f"Start dinner by {start}" and sent[0]["message"] == "Creamy Chicken Skillet", (start, sent))
        else:
            sent = await run("dinners_start")
            check("it names the time and the dinner", len(sent) == 2 and sent[0]["title"] == "Start dinner by 5:25 PM", sent)
        await house.fresh(alex)
    await runner.cleanup()
    check.done()


asyncio.run(main())
