import asyncio, json, shots
from playwright.async_api import async_playwright
U=shots.U; ok=True; D="family-kitchen-app-dinners"
def check(n,c,x=""):
    global ok; ok&=bool(c); print(("PASS " if c else "FAIL ")+n,"" if c else str(x)[:400])
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"])
        p=await shots.ctx(b,"alex",1700,1000,dark=True); p.set_default_timeout(9000); errs=[]; p.on("pageerror",lambda e:errs.append(str(e)))
        mk=lambda g:(lambda **k: g.evaluate("async m=>{try{return {ok:1,r:await document.querySelector('home-assistant').hass.callWS(m)}}catch(e){return {ok:0,e:e.message||e.code}}}",{**k,"type":"family_kitchen/"+k["type"]}))
        async def dinners(g):
            await g.goto(f"{U}/family_kitchen/dinners"); await g.wait_for_selector(D+" .day",timeout=40000); await g.wait_for_timeout(900)
        await dinners(p); ws=mk(p); M=json.load(open('/tmp/merged.json')); W=M["shopping_week"]
        async def fresh(): assert (await ws(type="import",file=M,replace=True))["ok"]; await p.wait_for_timeout(500)
        async def meals(): return {m["id"]:m for m in (await ws(type="export"))["r"]["meals"] if m["week"]==W}
        await fresh(); E=("Low","Medium","High"); m0=await meals()
        P={d:[m for m in m0.values() if m["day"]==d and m["slot"]=="Confirmed"] for d in("Mon","Tue","Wed","Thu","Fri","Sat","Sun")}; I={d:[m for m in m0.values() if m["day"]==d and m["slot"] in E] for d in P}
        print("   picked",{d:len(x) for d,x in P.items()},"ideas",{d:len(x) for d,x in I.items()})
        day=lambda g,d:g.locator(f'{D} .day[data-drop="{d}"]'); el=lambda g,i:g.locator(f'{D} [data-drag="{i}"]').first
        async def mid(l): r=await l.bounding_box(); return r["x"]+r["width"]/2,r["y"]+min(r["height"]/2,60)
        async def drag(g,src,dst,shot=None,cancel=False):
            x,y=await mid(src); u,v=dst if isinstance(dst,tuple) else await mid(dst); await g.mouse.move(x,y); await g.mouse.down(); await g.mouse.move(x+4,y); await g.mouse.move((x+u)/2,(y+v)/2,steps=6); await g.mouse.move(u,v,steps=6)
            t=await g.locator(D+" #ghost").inner_text() if await g.locator(D+" #ghost").count() else None
            if shot: await g.screenshot(path=shot)
            if cancel: await g.keyboard.press("Escape")
            await g.mouse.up(); await g.wait_for_timeout(600); return t
        same=lambda a,b:{k:(m["day"],m["slot"]) for k,m in a.items()}=={k:(m["day"],m["slot"]) for k,m in b.items()}
        # a click only reads
        s=I["Sun"][0]; await el(p,s["id"]).click(); await p.wait_for_selector(D+" dialog[open] #dt"); await p.wait_for_timeout(700); t=await p.locator(D+" dialog").inner_text()
        check("click opens the recipe on top",s["title"].split(" (")[0] in t and "Ingredients" in t and "Steps" in t and p.url.endswith("/dinners"),t[:200]); await p.screenshot(path="h_pop.png"); check("and picks nothing",same(m0,await meals()))
        await p.get_by_role("button",name="Close").click(); await p.wait_for_timeout(200)
        # hold without moving, slowly: still a click
        x,y=await mid(el(p,s["id"])); await p.mouse.move(x,y); await p.mouse.down(); await p.wait_for_timeout(700); await p.mouse.up(); await p.wait_for_timeout(500); check("a slow click reads too",await p.locator(D+" dialog[open]").count()==1 and same(m0,await meals())); await p.get_by_role("button",name="Close").click()
        # idea to its own empty night
        t=await drag(p,el(p,s["id"]),day(p,"Sun").locator(".spot"),"h_drag.png"); m=await meals(); check("idea dropped on its open night",m[s["id"]]["slot"]=="Confirmed" and m[s["id"]]["day"]=="Sun",t); check("no pop-up after a drop",await p.locator(D+" dialog[open]").count()==0); check("the message says so",await p.get_by_text(f"{s['title']} is on Sunday.").count()==1)
        await p.screenshot(path="h_toast.png"); await p.get_by_role("button",name="Undo").click(); await p.wait_for_timeout(500); check("undo",same(m0,await meals()))
        # a slip within its own list
        o=I["Sun"][1]; t=await drag(p,el(p,s["id"]),el(p,o["id"])); check("dropped within its own list: nothing",same(m0,await meals()) and "Drop it" in t,t)
        # idea to a day that has a dinner
        t=await drag(p,el(p,s["id"]),day(p,"Tue").locator(".spot"),"h_over.png"); m=await meals(); old=P["Tue"][0]; check("idea to another day, instead of what was there",m[s["id"]]["day"]=="Tue" and m[s["id"]]["slot"]=="Confirmed" and (m[old["id"]]["slot"] in E or old.get("added")),(t,m[old["id"]])); print("   ghost:",t); await p.get_by_role("button",name="Undo").click(); await p.wait_for_timeout(500); check("undo puts both back",same(m0,await meals()))
        # picked trades places, choices and servings travel along
        a,c=P["Mon"][0],P["Thu"][0]; t=await drag(p,el(p,a["id"]),day(p,"Thu")); m=await meals(); check("picked dinners trade places",(m[a["id"]]["day"],m[c["id"]]["day"])==("Thu","Mon") and "trades with" in t,t); print("   ghost:",t); check("nothing else moved",sum(m[k]["day"]!=m0[k]["day"] or m[k]["slot"]!=m0[k]["slot"] for k in m0)==2)
        r1=(await ws(type="place",week=W,day="Fri",meal=a["id"]))["r"]; await ws(type="meal",meal=a["id"],action="servings",value=9); r=await ws(type="undo",undo=r1["undo"]); check("undo refuses over a newer change",not r["ok"] and "changed again" in r["e"],r); await fresh()
        # outside, Escape, right button
        await drag(p,el(p,a["id"]),(800,90)); check("dropped outside: nothing",same(m0,await meals())); await drag(p,el(p,a["id"]),day(p,"Thu"),cancel=True); check("Escape lets go",same(m0,await meals()) and await p.locator(D+" #ghost").count()==0); await el(p,a["id"]).click(button="right"); await p.wait_for_timeout(200); check("right click does nothing",await p.locator(D+" dialog[open]").count()==0); await p.keyboard.press("Escape")
        # leftovers
        sun=day(p,"Sun"); lo=sun.locator('[data-drag="leftovers"]'); await lo.click(); await p.wait_for_timeout(300); check("leftovers click explains",await p.get_by_text("nothing to cook").count()==1 and same(m0,await meals())); await p.get_by_role("button",name="Close").click(); await drag(p,lo,sun.locator(".spot")); m=await meals(); L=[x for x in m.values() if x["type"]=="Leftovers" and x["slot"]=="Confirmed"]; check("leftovers dropped",len(L)==1 and L[0]["day"]=="Sun"); await p.get_by_role("button",name="Undo").click(); await p.wait_for_timeout(400); check("leftovers undone",same(m0,await meals()))
        # a change on another screen while dragging
        x,y=await mid(el(p,a["id"])); u,v=await mid(day(p,"Sun")); await p.mouse.move(x,y); await p.mouse.down(); await p.mouse.move(x+40,y+10,steps=4); await ws(type="meal",meal=P["Wed"][0]["id"],action="cooked",value=True); await p.wait_for_timeout(500); g=await p.locator(D+" #ghost").count(); await p.mouse.move(u,v,steps=5); await p.mouse.up(); await p.wait_for_timeout(600); m=await meals(); check("someone else's change doesn't break the drag",g==1 and m[a["id"]]["day"]=="Sun" and m[P["Wed"][0]["id"]]["cooked"]); check("and shows afterwards",await day(p,"Wed").locator(".picked.done").count()==1); await fresh()
        # picked: pop-up with the dinner's own buttons, and the days along the bottom
        await el(p,c["id"]).click(); await p.wait_for_timeout(700); t=await p.locator(D+" dialog").inner_text(); check("picked dinner: recipe and its buttons",all(w in t for w in("Planned for Thursday","We cooked it","Take it off Thursday","Servings to make","Steps","Move it to")),t[:300]); await p.screenshot(path="h_picked.png")
        await p.get_by_role("button",name="We cooked it").click(); await p.wait_for_timeout(500); check("cooked, stays open with ratings",(await meals())[c["id"]]["cooked"] and await p.get_by_role("button",name="Make again").count()==1); await p.get_by_role("button",name="Cooked. Undo").click(); await p.wait_for_timeout(300)
        await p.get_by_role("button",name="Move it to Sunday").click(); await p.wait_for_timeout(600); check("moved with the buttons",(await meals())[c["id"]]["day"]=="Sun" and await p.locator(D+" dialog[open]").count()==0 and await p.get_by_role("button",name="Undo").is_visible()); await p.get_by_role("button",name="Undo").click(); await p.wait_for_timeout(400); check("undone",same(m0,await meals()))
        await el(p,c["id"]).click(); await p.get_by_role("button",name="Move to next week").click(); await p.wait_for_timeout(400); check("carry over",(await meals())[c["id"]]["slot"]=="Carry over"); await el(p,c["id"]).click(); await p.get_by_role("button",name="Keep it this week").click(); await p.wait_for_timeout(400); check("keep",(await meals())[c["id"]]["slot"]=="Confirmed"); await p.get_by_role("button",name="Edit this recipe").click(); await p.wait_for_selector("#rec .rec"); check("edit opens its page","/recipes/" in p.url); await p.go_back(); await p.wait_for_selector(D+" .day")
        # keyboard
        await el(p,s["id"]).focus(); await p.keyboard.press("Enter"); await p.wait_for_timeout(500); await p.get_by_role("button",name="Put it on Sunday").focus(); await p.keyboard.press("Enter"); await p.wait_for_timeout(500); check("keyboard alone works",(await meals())[s["id"]]["slot"]=="Confirmed"); await fresh()
        # recipe tab is unchanged; Family Hub's page has it too
        await p.goto(f"{U}/family-hub/dinners"); await p.wait_for_selector("family-kitchen-dinners-card .day"); await p.wait_for_timeout(800); H="family-kitchen-dinners-card"; await p.locator(f'{H} [data-drag="{s["id"]}"]').first.click(); await p.wait_for_timeout(600); check("Family Hub: click reads",s["title"].split(" (")[0] in await p.locator(H+" dialog").inner_text() and same(m0,await meals())); await p.get_by_role("button",name="Close").click(); x,y=await mid(p.locator(f'{H} [data-drag="{s["id"]}"]').first); u,v=await mid(p.locator(f'{H} .day[data-drop="Sun"] .spot')); await p.mouse.move(x,y); await p.mouse.down(); await p.mouse.move(u,v,steps=8); await p.mouse.up(); await p.wait_for_timeout(500); check("Family Hub: drag picks",(await meals())[s["id"]]["slot"]=="Confirmed"); await fresh()
        # fingers: phone, then the wall
        for name,w,h in(("phone",390,844),("wall",1920,1080)):
            q=await shots.ctx(b,"sam",w,h,dark=True,mobile=True); q.set_default_timeout(9000); q.on("pageerror",lambda e:errs.append(str(e))); await dinners(q); c1=await q.context.new_cdp_session(q)
            T=lambda t,x=0,y=0:c1.send("Input.dispatchTouchEvent",{"type":t,"touchPoints":[] if t in("touchEnd","touchCancel") else [{"x":x,"y":y}]})
            top=lambda:q.evaluate("()=>{const f=(r)=>{for(const e of r.querySelectorAll('*')){if(e.localName=='family-kitchen-app-dinners')return e;if(e.shadowRoot){const z=f(e.shadowRoot);if(z)return z}}};return -f(document).getBoundingClientRect().top}")
            async def touch(src,to,hold=450,shot=None):
                await src.scroll_into_view_if_needed(); await q.wait_for_timeout(200); x,y=await mid(src); s0=await top(); await T("touchStart",x,y); await q.wait_for_timeout(hold); lifted=await q.locator(D+" #ghost").count()
                if callable(to): u,v=await to()
                else: u,v=to
                for i in range(1,9): await T("touchMove",x+(u-x)*i/8,y+(v-y)*i/8); await q.wait_for_timeout(25)
                g=await q.locator(D+" #ghost").inner_text() if await q.locator(D+" #ghost").count() else None
                if shot: await q.screenshot(path=shot)
                z=await top()-s0; await T("touchEnd"); await q.wait_for_timeout(700); return lifted,g,z if g else await top()-s0
            src=el(q,s["id"]); strip=lambda:mid(q.locator(D+' #strip [data-drop="Sun"]')) if w<1100 else mid(day(q,"Sun").locator(".spot"))
            l,g,moved=await touch(src,strip,shot=f"h_{name}.png"); m=await meals(); check(f"{name}: rest a finger, drag, drop",l==1 and m[s["id"]]["slot"]=="Confirmed" and m[s["id"]]["day"]=="Sun",(l,g,moved)); check(f"{name}: the page stayed still under the drag",abs(moved)<3,moved); check(f"{name}: no pop-up",await q.locator(D+" dialog[open]").count()==0); await fresh(); await q.wait_for_timeout(500)
            if w<1100:
                r=el(q,P["Wed"][0]["id"]); await r.scroll_into_view_if_needed(); x,y=await mid(r); l,g,moved=await touch(r,(x,y-250 if y>400 else y+250),hold=30); check(f"{name}: a swipe scrolls and picks nothing",g is None and abs(moved)>60 and same(m0,await meals()),(g,moved))
            await el(q,s["id"]).scroll_into_view_if_needed(); await q.wait_for_timeout(500); x,y=await mid(el(q,s["id"])); await q.touchscreen.tap(x,y); await q.wait_for_timeout(800); check(f"{name}: a tap reads",await q.locator(D+" dialog[open]").count()==1 and same(m0,await meals())); await q.screenshot(path=f"h_{name}_pop.png"); await q.get_by_role("button",name="Close").click()
            await q.wait_for_timeout(200); await T("touchStart",x,y); await q.wait_for_timeout(600); await T("touchEnd"); await q.wait_for_timeout(600); check(f"{name}: a long press without moving reads too",await q.locator(D+" dialog[open]").count()==1 and same(m0,await meals()))
        check("no page errors",not errs,errs); print("ALL PASSED" if ok else "SOMETHING FAILED"); await b.close()
asyncio.run(main())
