import asyncio, json, shots, os
from playwright.async_api import async_playwright
U=shots.U
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"]); M=json.load(open('/tmp/merged.json'))
        p=await shots.ctx(b,"alex",1920,1080,dark=True); p.set_default_timeout(12000)
        ws=lambda **k:p.evaluate("async m=>document.querySelector('home-assistant').hass.callWS(m)",k)
        await shots.go(p,"recipes","family-kitchen-recipes-card"); await ws(type="family_kitchen/import",file=M,replace=True)
        fs=['ph2/'+f for f in sorted(os.listdir('ph2'))]
        await p.evaluate("()=>{const i=document.createElement('input');i.type='file';i.multiple=true;i.id='fkp';document.body.append(i)}"); await p.locator('#fkp').set_input_files(fs)
        await p.evaluate("async()=>{const find=(r)=>{for(const e of r.querySelectorAll('*')){if(e.localName==='family-kitchen-recipes-card')return e; if(e.shadowRoot){const f=find(e.shadowRoot); if(f)return f}}};const c=find(document.querySelector('home-assistant').shadowRoot); for(const f of document.querySelector('#fkp').files) await c.addPhoto(f.name.slice(0,32),f)}")
        R=next(r["id"] for r in M["recipes"] if r["name"]=="Creamy Tuscan Salmon")
        for name,w,h,mob in(("wall",1920,1080,True),("phone",390,844,True)):
            q=await shots.ctx(b,"sam",w,h,dark=True,mobile=mob)
            for tab in("dinners","groceries","recipes","ingredients","recipes/"+R):
                await q.goto(f"{U}/family_kitchen/{tab}"); await q.wait_for_selector("family-kitchen-panel #view > *",timeout=40000); await q.wait_for_timeout(1800); await q.screenshot(path=f"t_{name}_{tab.split('/')[0]}{'_one' if '/' in tab else ''}.png")
        await b.close()
asyncio.run(main())
