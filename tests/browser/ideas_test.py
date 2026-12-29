import asyncio, json, shots, os, shutil
from playwright.async_api import async_playwright
U=shots.U; D="family-kitchen-app-dinners"; ok=True
def check(n,c,x=""):
    global ok; ok&=bool(c); print(("PASS " if c else "FAIL ")+n,"" if c else str(x)[:300])
CARD="const find=(r)=>{for(const e of r.querySelectorAll('*')){if(e.localName==='family-kitchen-recipes-card')return e; if(e.shadowRoot){const f=find(e.shadowRoot); if(f)return f}}};"
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"]); p=await shots.ctx(b,"alex",1920,1080,dark=True); p.set_default_timeout(15000)
        ws=lambda **k:p.evaluate("async m=>document.querySelector('home-assistant').hass.callWS(m)",k)
        await shots.go(p,"recipes","family-kitchen-recipes-card"); M=json.load(open('/tmp/merged.json')); await ws(type="family_kitchen/import",file=M,replace=True); W=M["shopping_week"]
        ideas=[m for m in M["meals"] if m["week"]==W and m["slot"] in("Low","Medium","High") and m.get("recipe")]; rids=list(dict.fromkeys(m["recipe"] for m in ideas)); some=[r for i,r in enumerate(rids) if i%3!=2]
        src=sorted(os.listdir('ph')); os.makedirs('ph2',exist_ok=True); fs=[]
        for i,r in enumerate(some): shutil.copy('ph/'+src[i%len(src)],f'ph2/{r}.jpg'); fs.append(f'ph2/{r}.jpg')
        await p.evaluate("()=>{const i=document.createElement('input');i.type='file';i.multiple=true;i.id='fkp';document.body.append(i)}"); await p.locator('#fkp').set_input_files(fs)
        out=await p.evaluate("async()=>{"+CARD+"const c=find(document.querySelector('home-assistant').shadowRoot); const out=[]; for(const f of document.querySelector('#fkp').files) out.push(await c.addPhoto(f.name.slice(0,32),f)); return out}"); check("photos loaded",all(out),out)
        await ws(type="family_kitchen/meal",meal=next(m["id"] for m in M["meals"] if m["week"]==W and m["day"]=="Wed" and m["slot"]=="Confirmed"),action="put_back") if False else None
        want=sum(m["recipe"] in some for m in ideas)
        for name,w,h,mob in(("wall",1920,1080,True),("computer",1288,947,False),("tablet",1000,800,True),("phone",390,844,True)):
            q=await shots.ctx(b,"sam",w,h,dark=True,mobile=mob); q.set_default_timeout(9000); await q.goto(f"{U}/family_kitchen/dinners"); await q.wait_for_selector(D+" .day",timeout=40000); await q.wait_for_timeout(700)
            for d in("Mon","Wed"): await q.locator(f'{D} .day[data-drop="{d}"] summary').click()
            n=await q.locator(D+" .option img").count(); check(f"{name}: every idea with a photo shows it",n==want,(n,want))
            await q.locator(f'{D} .day[data-drop="Sun"]').scroll_into_view_if_needed(); await q.wait_for_timeout(1200)
            bad=await q.evaluate("()=>{const f=(r)=>{for(const e of r.querySelectorAll('*')){if(e.localName=='family-kitchen-app-dinners')return e;if(e.shadowRoot){const z=f(e.shadowRoot);if(z)return z}}};const c=f(document);return [...c.shadowRoot.querySelectorAll('.option')].filter(o=>!o.closest('details:not([open])')&&(o.scrollWidth>o.clientWidth+1||[...o.querySelectorAll('img')].some(i=>i.getBoundingClientRect().top<innerHeight&&!i.naturalWidth))).map(o=>o.textContent)}"); check(f"{name}: loaded, nothing sticks out",not bad,bad); await q.screenshot(path=f"i_{name}.png")
        # drag one by its photo
        s=next(m for m in ideas if m["day"]=="Sun" and m["recipe"] in some); await p.goto(f"{U}/family_kitchen/dinners"); await p.wait_for_selector(D+" .day"); await p.wait_for_timeout(1000); r=await p.locator(f'{D} [data-id="{s["id"]}"] img').bounding_box(); t=await p.locator(f'{D} .day[data-drop="Sun"] .spot').bounding_box(); await p.mouse.move(r["x"]+30,r["y"]+20); await p.mouse.down(); await p.mouse.move(t["x"]+60,t["y"]+40,steps=8); await p.mouse.up(); await p.wait_for_timeout(600); m=next(x for x in (await ws(type="family_kitchen/export"))["meals"] if x["id"]==s["id"]); check("dragged by its photo",m["slot"]=="Confirmed" and m["day"]=="Sun")
        print("ALL PASSED" if ok else "SOMETHING FAILED"); await b.close()
asyncio.run(main())
