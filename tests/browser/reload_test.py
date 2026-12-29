import asyncio, json, shots, re
from playwright.async_api import async_playwright
U=shots.U; F="/home/claude/family-kitchen/custom_components/family_kitchen/frontend/app.js"
async def main():
    src=open(F).read()
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"]); p=await shots.ctx(b,"alex",1200,800)
        async def title(): await p.goto(f"{U}/family_kitchen/dinners"); await p.wait_for_selector("family-kitchen-panel .bar b",timeout=40000); return await p.locator("family-kitchen-panel .bar b").inner_text(), await p.evaluate("()=>document.querySelector('home-assistant').hass.panels.family_kitchen.config._panel_custom.module_url")
        rel=lambda:p.evaluate("async()=>{const h=document.querySelector('home-assistant').hass;const e=(await h.callWS({type:'config_entries/get',domain:'family_kitchen'}))[0];return h.callApi('POST','config/config_entries/entry/'+e.entry_id+'/reload')}")
        a=await title()
        try: open(F,"w").write(src.replace("<b>Family Kitchen</b>","<b>New pages</b>")); await rel(); await p.wait_for_timeout(1500); c=await title()
        finally: open(F,"w").write(src)
        errs=[]; p.on("pageerror",lambda e:errs.append(str(e))); await rel(); await p.wait_for_timeout(4000); n=await p.locator("family-kitchen-app-dinners .day").count(); print("PASS" if n==7 and not any("define" in e for e in errs) else "FAIL","an open screen comes back by itself",n,errs)
        d=await title(); print("PASS" if a[0]==d[0]=="Family Kitchen" and c[0]=="New pages" and a[1]==d[1]!=c[1] else "FAIL","new pages after a reload, and back",a,c,d); await b.close()
asyncio.run(main())
