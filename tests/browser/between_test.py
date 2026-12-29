import asyncio, json, shots
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"]); errs=[]
        for who,w,h in(("alex",1700,1000),("sam",390,844)):
            p=await shots.ctx(b,who,w,h,dark=True); p.set_default_timeout(15000); p.on("pageerror",lambda e:errs.append(str(e)))
            for v in("dinners","groceries","recipes"):
                await shots.go(p,v,f"family-kitchen-{v}-card"); print(who,v,len(await p.locator(f"family-kitchen-{v}-card .page").inner_text()))
            await p.locator(".entry").first.click(); await p.get_by_role("button",name="Edit amounts").wait_for(); print("  recipe opens; 'Edit everything' shown:",await p.get_by_role("button",name="Edit everything").count())
            await p.get_by_role("button",name="Close").click(); await shots.go(p,"dinners","family-kitchen-dinners-card"); await p.locator(".picked").first.click(); await p.get_by_role("button",name="We cooked it").click(); await p.wait_for_timeout(600); print("  cooked:",await p.get_by_role("button",name="Cooked. Undo").count()); await p.get_by_role("button",name="Cooked. Undo").click(); await p.wait_for_timeout(400)
        print("errors",errs); print(await p.evaluate("()=>!!document.querySelector('home-assistant').hass.panels.family_kitchen"),"= new app present"); await b.close()
asyncio.run(main())
