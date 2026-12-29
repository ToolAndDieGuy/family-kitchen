import asyncio, json, sys
from playwright.async_api import async_playwright
T=json.load(open('/home/claude/private/tokens.json')); U="http://localhost:8123"
async def ctx(b,who,w,h,dark=False,mobile=False):
    c=await b.new_context(viewport={"width":w,"height":h},color_scheme="dark" if dark else "light",has_touch=mobile,device_scale_factor=1)
    t=dict(T[who]); t.update(hassUrl=U,clientId=U+"/",expires=4102444800000)
    await c.add_init_script(f"localStorage.setItem('hassTokens',{json.dumps(json.dumps(t))});localStorage.setItem('dockedSidebar','\"always_hidden\"')")
    p=await c.new_page(); p.on("pageerror",lambda e:print("PAGE ERROR",e,getattr(e,"stack",None))); p.on("console",lambda m: m.type=="error" and print("console",m.text[:200])); return p
async def go(p,v,tag):
    await p.goto(f"{U}/family-hub/{v}"); await p.wait_for_selector(tag+" .page > *",timeout=40000); await p.wait_for_timeout(1500)
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"])
        p=await ctx(b,"alex",1920,1080)
        for v in("dinners","groceries","recipes"):
            await go(p,v,f"family-kitchen-{v}-card"); await p.screenshot(path=f"s_{v}.png")
        await p.get_by_role("searchbox").fill("tuscan"); await p.get_by_text("Creamy Tuscan Chicken Soup").click(); await p.wait_for_timeout(600); await p.screenshot(path="s_recipe.png")
        await p.get_by_role("button",name="Edit amounts").click(); await p.wait_for_timeout(400); await p.screenshot(path="s_edit.png")
        await go(p,"dinners","family-kitchen-dinners-card"); await p.get_by_text("Venison Roast").click(); await p.wait_for_timeout(400); await p.get_by_role("button",name="We cooked it").click(); await p.wait_for_timeout(500); await p.screenshot(path="s_meal.png")
        await p.get_by_role("button",name="Make again").click(); await p.get_by_role("button",name="Close").click(); await p.get_by_text("Baked Ziti").click(); await p.wait_for_timeout(500)
        await p.locator("details summary").nth(3).click(); await p.wait_for_timeout(300); await p.screenshot(path="s_dinners2.png")
        await p.get_by_role("button",name="Start next week").click(); await p.wait_for_timeout(300); await p.screenshot(path="s_newweek.png"); await p.get_by_role("button",name="Not yet").click()
        await go(p,"recipes","family-kitchen-recipes-card"); await p.get_by_role("searchbox").fill("mostac"); await p.get_by_text("Mostaccioli").click(); await p.wait_for_timeout(500); await p.get_by_role("button",name="Sunday").click(); await p.wait_for_timeout(600)
        await go(p,"groceries","family-kitchen-groceries-card"); await p.get_by_text("Baby spinach").click(); await p.wait_for_timeout(300); await p.screenshot(path="s_groc2.png")
        q=await ctx(b,"sam",390,844,dark=True,mobile=True)
        for v in("dinners","groceries","recipes"):
            await go(q,v,f"family-kitchen-{v}-card"); await q.screenshot(path=f"m_{v}.png")
        await b.close()
if __name__=="__main__": asyncio.run(main())
