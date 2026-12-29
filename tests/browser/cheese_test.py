import asyncio, json, shots
from playwright.async_api import async_playwright
U=shots.U; ok=True
def check(n,c,x=""):
    global ok; ok&=bool(c); print(("PASS " if c else "FAIL ")+n,"" if c else str(x)[:400])
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"]); p=await shots.ctx(b,"alex",1500,1000,dark=True); p.set_default_timeout(9000)
        await p.goto(f"{U}/family_kitchen/groceries"); await p.wait_for_selector("family-kitchen-app-groceries .page > *",timeout=40000)
        ws=lambda **k:p.evaluate("async m=>{try{return {ok:1,r:await document.querySelector('home-assistant').hass.callWS(m)}}catch(e){return {ok:0,e:e.message||e.code}}}",{**k,"type":"family_kitchen/"+k["type"]})
        view=lambda:p.evaluate("()=>new Promise(async r=>{let u;u=await document.querySelector('home-assistant').hass.connection.subscribeMessage(v=>{r(v);setTimeout(()=>u&&u(),50)},{type:'family_kitchen/subscribe'})})")
        M=json.load(open('/tmp/merged.json')); W=M["shopping_week"]; I={i["name"]:i["id"] for i in M["ingredients"]}
        assert (await ws(type="import",file=M,replace=True))["ok"]; o=(await ws(type="export"))["r"]; blk=[i for i in o["ingredients"] if i["name"].endswith(", block")]; check("one block was added, for Parmesan",[i["name"] for i in blk]==["Parmesan, block"],blk); check("everything else as it was",len(o["ingredients"])==len(M["ingredients"])+1 and all(next(x for x in o["recipes"] if x["id"]==r["id"])["lines"]==r["lines"] for r in M["recipes"]))
        assert (await ws(type="import",file=o,replace=True))["ok"]; check("a saved copy doesn't get a second one",sum(i["name"]=="Parmesan, block" for i in (await ws(type="export"))["r"]["ingredients"])==1)
        both=[r for r in M["recipes"] if any(l["ingredient"]==I["Parmesan, shredded"] for l in r["lines"]) and r["servings"]]; v=await view(); n0={x["name"]:x["need"] for x in v["list"]["buy"]+v["list"]["have"]}; print("   before:",{k:x for k,x in n0.items() if "Parm" in k})
        r=(await ws(type="add_meal",week=W,day="Sun",recipe=both[0]["id"])); v=await view(); L=v["list"]; parm=[x for x in L["buy"]+L["have"] if "Parm" in x["name"]]; print("   after adding",both[0]["name"],[(x["name"],x["need"],x["packages"],x["package"],x.get("forms")) for x in parm]); check("one line, a block",len(parm)==1 and parm[0]["name"]=="Parmesan, block" and abs(parm[0]["need"]-sum(f["need"] for f in parm[0]["forms"]))<.05)
        await p.wait_for_timeout(500); check("the page says what it's for",await p.get_by_text("In one piece, for").count()==1); await p.screenshot(path="k_groc.png")
        bid=blk[0]["id"]; await p.locator(f'[data-do=expand][data-id="{parm[0]["ingredient"]}"]').click(); f=p.locator(f'#h{parm[0]["ingredient"]}'); await f.fill("2"); await f.blur(); await p.wait_for_timeout(500); x=next(x for x in (await view())["list"]["buy"] if x["name"]=="Parmesan, block"); check("on hand counts",x["on_hand"]==2,x); f=p.locator(f'#p{parm[0]["ingredient"]}'); await f.fill("16"); await f.blur(); await p.wait_for_timeout(500); x=next(x for x in (await view())["list"]["buy"] if x["name"]=="Parmesan, block"); check("block size can be set",x["package_size"]==16 and x["packages"]==1,x)
        await ws(type="ingredient",ingredient=I["Parmesan, grated"],changes={"have_it":True}); v=await view(); check("a tub in the house: back to one form",[x["name"] for x in v["list"]["buy"] if "Parm" in x["name"]]==["Parmesan, shredded"]); await ws(type="ingredient",ingredient=I["Parmesan, grated"],changes={"have_it":False})
        r=await ws(type="approve",week=W,fingerprint=(await view())["list"]["fingerprint"]); print("   approve:",r["ok"],r.get("e","")); check("the approval holds the block",not r["ok"] or not (await view())["approval"]["changes"])
        print("ALL PASSED" if ok else "SOMETHING FAILED"); await b.close()
asyncio.run(main())
