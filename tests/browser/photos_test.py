import asyncio, json, shots, os
from playwright.async_api import async_playwright
D='/home/claude/private/export/outer/'; P=[p for p in json.load(open('/home/claude/private/photos.json')) if not p[2].startswith('http')]
ok=True
def check(n,c,x=""):
    global ok; ok&=bool(c); print(("PASS " if c else "FAIL ")+n,x)
CARD="""const find=(r)=>{for(const e of r.querySelectorAll('*')){if(e.localName==='family-kitchen-recipes-card')return e; if(e.shadowRoot){const f=find(e.shadowRoot); if(f)return f}}};"""
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"])
        p=await shots.ctx(b,"alex",1920,1080,dark=True); p.set_default_timeout(15000)
        ws=lambda **k: p.evaluate("async m=>{try{return {ok:1,r:await document.querySelector('home-assistant').hass.callWS(m)}}catch(e){return {ok:0,e:e.message||e.code}}}",k)
        await shots.go(p,"recipes","family-kitchen-recipes-card")
        # bulk route, as it will be done on the live system
        await p.evaluate("()=>{const i=document.createElement('input');i.type='file';i.multiple=true;i.id='fkp';document.body.append(i)}")
        os.makedirs('/home/claude/private/ph',exist_ok=True); fs=[]
        for rid,n,u in P:
            f=f'/home/claude/private/ph/{rid}.jpg'; open(f,'wb').write(open(D+u,'rb').read()); fs.append(f)
        await p.locator('#fkp').set_input_files(fs)
        out=await p.evaluate("async()=>{"+CARD+"const c=find(document.querySelector('home-assistant').shadowRoot); const out=[]; for(const f of document.querySelector('#fkp').files) out.push(await c.addPhoto(f.name.slice(0,32),f)); return out}")
        check("26 photos loaded",out==[True]*26,len(out))
        F=(await ws(type="family_kitchen/export"))["r"]; have={r["id"]:r.get("photo") for r in F["recipes"] if r.get("photo")}
        check("each on its own recipe",set(have)=={x[0] for x in P} and len(set(have.values()))==26)
        await p.wait_for_timeout(1500); await p.screenshot(path="p_list.png")
        rid,name,_=[x for x in P if x[1]=="Baklava"][0]
        await p.get_by_label("Search by name or ingredient").fill("sunday pot"); await p.wait_for_timeout(300); await p.get_by_role("button",name="Sunday Pot Roast").click(); await p.wait_for_timeout(1200); await p.screenshot(path="p_rec.png")
        # change and remove by hand
        old=have[[x for x in P if x[1]=="Sunday Pot Roast"][0][0]]
        await p.get_by_role("button",name="Edit amounts").click(); await p.wait_for_timeout(400)
        async with p.expect_file_chooser() as fc: await p.get_by_role("button",name="Change the photo").click()
        await (await fc.value).set_files(f'/home/claude/private/ph/{rid}.jpg'); await p.wait_for_timeout(2500)
        g=lambda i: p.evaluate("async i=>(await fetch('/api/image/serve/'+i+'/original',{cache:'no-store'})).status",i)
        check("replaced photo is thrown away",await g(old)==404)
        new=[r for r in (await ws(type="family_kitchen/export"))["r"]["recipes"] if r["name"]=="Sunday Pot Roast"][0]; check("new one is there",await g(new["photo"])==200)
        await p.get_by_role("button",name="Remove the photo").click(); await p.wait_for_timeout(1200)
        check("removed",await g(new["photo"])==404 and await p.locator("dialog img.photo").count()==0)
        async with p.expect_file_chooser() as fc: await p.get_by_role("button",name="Add a photo").click()
        await (await fc.value).set_files({"name":"x.jpg","mimeType":"image/jpeg","buffer":b"not a picture"}); await p.wait_for_timeout(800)
        check("unreadable file explained",await p.get_by_text("couldn't be opened").count()==1)
        # another image in HA, such as a profile picture, can't be claimed
        pid=await p.evaluate("""async()=>{const c=document.createElement('canvas');c.width=c.height=9;c.getContext('2d').fillRect(0,0,9,9);const bl=await new Promise(r=>c.toBlob(r,'image/png'));const f=new FormData();f.append('file',new File([bl],'person.png',{type:'image/png'}));return (await (await document.querySelector('home-assistant').hass.fetchWithAuth('/api/image/upload',{method:'POST',body:f})).json()).id}""")
        for bad in (pid,"f"*32,"../../secrets"): r=await ws(type="family_kitchen/set_photo",recipe=new["id"],photo=bad); check("refused: "+bad[:12],not r["ok"],r.get("e"))
        check("profile picture still there",await g(pid)==200)
        E=(await ws(type="family_kitchen/export"))["r"]; r=await ws(type="family_kitchen/import",file=E,replace=True); check("photos survive save and load",(await ws(type="family_kitchen/export"))["r"]==E)
        ids={x[1]:x[0] for x in P}; await p.evaluate("()=>1")
        for n,d in (("Tuscan Chicken Gnocchi","Sat"),("Dutch Oven Lasagna","Sun"),("French Onion Beef Pasta","Mon")): await ws(type="family_kitchen/add_meal",week=E["shopping_week"],day=d,recipe=ids[n])
        await shots.go(p,"dinners","family-kitchen-dinners-card"); await p.wait_for_timeout(1500); await p.screenshot(path="p_din.png")
        q=await shots.ctx(b,"sam",390,844,dark=True,mobile=True); q.set_default_timeout(15000)
        await shots.go(q,"recipes","family-kitchen-recipes-card"); await q.wait_for_timeout(1000); await q.screenshot(path="p_ph1.png")
        await q.locator(".entry.pic").first.click(); await q.wait_for_timeout(1000); await q.screenshot(path="p_ph2.png")
        await q.get_by_role("button",name="Close").click(); await q.get_by_label("Search by name or ingredient").fill("mostacc"); await q.wait_for_timeout(300); await q.locator(".entry").first.click(); await q.wait_for_timeout(500)
        async with q.expect_file_chooser() as fc: await q.get_by_role("button",name="Add a photo").click()
        await (await fc.value).set_files(f'/home/claude/private/ph/{rid}.jpg'); await q.wait_for_timeout(2500); check("Sam adds one from a phone",await q.locator("dialog img.photo").count()==1)
        check("no sideways scroll",not await q.evaluate("document.documentElement.scrollWidth>innerWidth"))
        await b.close(); print("PHOTOS ALL PASS" if ok else "PHOTOS FAILED")
asyncio.run(main())
