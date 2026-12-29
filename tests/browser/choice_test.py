import asyncio, json, re, aiohttp, shots
from playwright.async_api import async_playwright
src=open('/home/claude/private/duet_test.py').read()
# the same sign-in, sockets and MCP helpers as duet_test, up to where its checks begin
head=src[:src.index('        tools=[t["name"] for t')]; body='''
        await flow("/api/config/config_entries/options/flow",eid,{"meal_row":3,"ai_changes":True}); await asyncio.sleep(2)
        E=(await alex(K+"export"))["result"]; R={r["name"]:r for r in E["recipes"]}; I={i["name"]:i for i in E["ingredients"]}; WK=E["shopping_week"]
        async def view(ws=alex,w=None):
            await ws(K+"subscribe",**({"week":w} if w else {})); await ws("get_config"); return ws.ev[-1]
        async def no(label,**a):
            b=(await alex(K+"export"))["result"]; r=await mon(**a); check("refused: "+label,not r["success"] and b==(await alex(K+"export"))["result"],r.get("error",{}).get("message"))
        # A person makes a choice out of an ordinary recipe
        SP=R["Shepherd's Pie"]; at=[i for i,l in enumerate(SP["lines"]) if l["ingredient"]==I["Ground beef, 90% lean"]["id"]][0]; beef=I["Ground beef, 90% lean"]["id"]; ven=I["Venison, ground"]["id"]
        r=await mon(K+"add_line",recipe=SP["id"],wording="1 lb ground venison",qty=1,ingredient=ven,instead_of={"line":at,"ingredient":beef}); check("Sam adds venison instead of beef",r["success"],r.get("error"))
        r=(await mon(K+"recipe",recipe=SP["id"]))["result"]; check("it reads Meat: Beef or Venison, beef usual",[(c["group"],[(o["name"],o["usual"]) for o in c["options"]]) for c in r["choices"]]==[("Meat",[("Beef",True),("Venison",False)])],r["choices"])
        await no("the same version twice",type=K+"add_line",recipe=SP["id"],wording="",qty=1,ingredient=I["Venison steak"]["id"],instead_of={"line":0,"ingredient":"f"*32})
        mid=(await mon(K+"add_meal",week=WK,day="Sun",recipe=SP["id"]))["result"]
        need=lambda v:{l["name"]:l["need"] for l in v["list"]["buy"]+v["list"]["have"]}
        v0=await view(); a=need(v0)
        await mon(K+"meal",meal=mid,action="pick",value={"group":"Meat","options":["Venison"]}); b=need(await view())
        await mon(K+"meal",meal=mid,action="pick",value={"group":"Meat","options":["Beef","Venison"]}); c=need(await view())
        await mon(K+"meal",meal=mid,action="pick",value={"group":"Meat","options":[]}); d=need(await view())
        B,V="Ground beef, 90% lean","Venison, ground"; q=a[B]
        check("beef by default, then venison, then half of each, then the usual again",b.get(B) is None and b[V]==a.get(V,0)+q and c[B]==q/2 and c[V]==a.get(V,0)+q/2 and d==a,(a.get(B),a.get(V),b.get(V),c.get(B),c.get(V)))
        await no("a version that isn't offered",type=K+"meal",meal=mid,action="pick",value={"group":"Meat","options":["Lamb"]}); await no("a group that isn't there",type=K+"meal",meal=mid,action="pick",value={"group":"Greens","options":["Kale"]}); await no("not a pick at all",type=K+"meal",meal=mid,action="pick",value="Venison")
        # Approval follows
        x=await view(); r=await mon(K+"approve",week=WK,fingerprint=x["list"]["fingerprint"]); check("approved",r["success"],r.get("error"))
        await mon(K+"meal",meal=mid,action="pick",value={"group":"Meat","options":["Venison"]}); x=await view(); check("changing the meat undoes the approval, and says why",x["approval"]["changes"]!=[],x["approval"]["changes"]); g=await good("get_shopping_list"); check("Duet is told to stop",g["status"].startswith("changed"))
        p=await good("get_plan"); pick=[m for m in p["days"][6]["picked"] if m["dinner"]=="Shepherd's Pie"][0]; check("Duet sees the choice and what's being bought",pick["choices"]==[{"choice":"Meat","versions":["Beef","Venison"],"usual":"Beef","buying":["Venison"]}],pick.get("choices"))
        # Usual, removing, carrying over
        vi=len(SP["lines"]); await mon(K+"make_usual",recipe=SP["id"],line=vi,ingredient=ven); r=(await mon(K+"recipe",recipe=SP["id"]))["result"]; check("venison can be made the usual one",[o["usual"] for o in r["choices"][0]["options"]]==[False,True]); await mon(K+"make_usual",recipe=SP["id"],line=at,ingredient=beef)
        # Duet
        async def bad(label,has,n,**a):
            b=(await alex(K+"export"))["result"]; o,d=await call(n,**a); check("refused: "+label,not o and has.lower() in str(d).lower() and b==(await alex(K+"export"))["result"],str(d)[:210])
        two=[{"wording":"2 lb ground beef","item":B,"choice":"Meat: Beef","usual":True},{"wording":"2 lb ground venison","item":V,"choice":"Meat: Venison"},{"wording":"2 garlic cloves","item":"Garlic"}]
        await bad("only one version","only one version","add_recipe",name="Test Loaf",servings=4,ingredients=[two[0],two[2]]); await bad("no usual one","exactly one","add_recipe",name="Test Loaf",servings=4,ingredients=[{k:v for k,v in two[0].items() if k!="usual"},two[1]]); await bad("two usual ones","exactly one","add_recipe",name="Test Loaf",servings=4,ingredients=[two[0],{**two[1],"usual":True}]); await bad("a choice without a colon","has to look like","add_recipe",name="Test Loaf",servings=4,ingredients=[{**two[0],"choice":"Beef"},two[1]]); await bad("a Favorite","tier","add_recipe",name="Test Loaf",servings=4,tier="Favorites",ingredients=two)
        a=await good("add_recipe",name="Test Loaf",servings=4,effort="Medium",tier="Bulk",ingredients=two); r=[r for r in (await alex(K+"export"))["result"]["recipes"] if r["name"]=="Test Loaf"][0]; check("Duet adds one to Bulk with a choice; cooks read one version",a["to_fix"]==[] and r["tier"]=="Bulk" and r["written"]==["2 lb ground beef","2 garlic cloves"],(a["to_fix"],r["written"]))
        check("Bulk can be listed",[x["name"] for x in (await good("find_recipes",tier="Bulk"))["recipes"]]==["Test Loaf"])
        a=await good("correct_recipe",recipe="Test Loaf",change_lines=[{"line":1,"item":B,"qty":1.5}]); check("correcting an amount keeps the choice",a["shopping_lines"][0]["choice"]=="Meat: Beef" and a["shopping_lines"][0]["usual"],a["shopping_lines"][0])
        a=await good("correct_recipe",recipe="Chilli",change_lines=[{"line":[l["line"] for l in (await good("get_recipe",recipe="Chilli"))["shopping_lines"] if "beef" in l["item"].lower() and "broth" not in l["item"].lower()][0],"item":"Ground beef, 93% lean","choice":"Meat: Beef","usual":True}],add_ingredients=[{"wording":"2 lb ground venison","item":V,"choice":"Meat: Venison"}]); r=[r for r in (await alex(K+"export"))["result"]["recipes"] if r["name"]=="Chilli"][0]; check("Duet gives an old recipe a choice",r["review"]["what"]==["Ground beef, 93% lean: Meat: Beef, the usual one","Venison, ground added: 2 lb (Meat: Venison)"],r["review"]["what"])
        await mon(K+"review",recipe=r["id"],action="undo"); check("and it can be undone",[x for x in (await alex(K+"export"))["result"]["recipes"] if x["name"]=="Chilli"][0]["lines"]==R["Chilli"]["lines"])
        await bad("suggesting a version that isn't offered","has no choice","suggest_dinners",week="2026-12-28",dinners=[{"day":"Mon","recipe":"Test Loaf","choices":["Meat: Lamb"]}])
        await good("suggest_dinners",week="2026-12-28",dinners=[{"day":"Tue","recipe":"Test Loaf","choices":["Meat: Venison"],"why":"Uses the freezer"},{"day":"Tue","recipe":"Shepherd's Pie"}]); w=await view(w="2026-12-28"); m=[m for m in w["meals"] if m["title"]=="Test Loaf"][0]; check("a suggestion comes with its meat",[(o["name"],o["share"]) for o in m["choices"][0]["options"]]==[("Beef",0),("Venison",1)])
        E=(await alex(K+"export"))["result"]; await alex(K+"import",file=E,replace=True); check("saving and loading keeps it all",(await alex(K+"export"))["result"]==E)
        old=json.loads(json.dumps(E)); L=[r for r in old["recipes"] if r["name"]=="Test Loaf"][0]["lines"]; L[1]["usual"]=True; await alex(K+"import",file=old,replace=True); check("a file with two usual ones is put right",[l.get("usual") for l in [r for r in (await alex(K+"export"))["result"]["recipes"] if r["name"]=="Test Loaf"][0]["lines"]]==[True,False,None]); await alex(K+"import",file=E,replace=True)
        # Pages
        async with async_playwright() as pw:
            br=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"]); pg=await shots.ctx(br,"alex",1920,1080,dark=True); pg.set_default_timeout(12000)
            await shots.go(pg,"dinners","family-kitchen-dinners-card"); await pg.screenshot(path="g_din.png"); await pg.locator(".picked",has_text="Shepherd").click(); await pg.wait_for_timeout(500); await pg.get_by_role("button",name="Half and half").click(); await pg.wait_for_timeout(700); await pg.screenshot(path="g_pick.png")
            x=need(await view()); check("Half and half on the page",x[B]==q/2,x.get(B)); await pg.get_by_role("button",name="Close").click()
            await shots.go(pg,"groceries","family-kitchen-groceries-card"); await pg.get_by_text("Venison, ground").first.click(); await pg.wait_for_timeout(500); await pg.screenshot(path="g_groc.png")
            await shots.go(pg,"recipes","family-kitchen-recipes-card"); await pg.get_by_role("button",name="Bulk").click(); await pg.wait_for_timeout(300); check("Bulk filter",await pg.locator(".entry").count()==1)
            await pg.get_by_role("button",name="Bulk").click(); await pg.get_by_label("Search by name or ingredient").fill("mostacc"); await pg.wait_for_timeout(300); await pg.locator(".entry").first.click(); await pg.wait_for_timeout(500); await pg.get_by_role("button",name="Edit amounts").click(); await pg.wait_for_timeout(300)
            await pg.get_by_role("button",name="Add an ingredient").click(); await pg.wait_for_timeout(500); await pg.locator('[data-f="name"]').fill("venison, ground"); await pg.wait_for_timeout(200); await pg.locator(".picks button").first.click(); await pg.wait_for_timeout(400); await pg.locator('[data-f="qty"]').fill("1"); o=await pg.locator('[data-f="instead"] option').all_text_contents(); s=[t for t in o if "sausage" in t.lower() or "beef" in t.lower() or "ground" in t.lower()]
            await pg.locator('[data-f="instead"]').select_option(label=(s or o[1:])[0]); await pg.screenshot(path="g_form.png"); await pg.get_by_role("button",name="Add it").click(); await pg.wait_for_timeout(900); check("a choice made on the page",await pg.get_by_role("button",name="Make this the usual one").count()==1,(s or o[1:])[0]); await pg.screenshot(path="g_edit.png")
            ph=await shots.ctx(br,"sam",390,844,dark=True,mobile=True); await shots.go(ph,"dinners","family-kitchen-dinners-card"); await ph.locator(".picked",has_text="Shepherd").click(); await ph.wait_for_timeout(600); await ph.screenshot(path="g_ph.png"); check("no sideways scroll",not await ph.evaluate("document.documentElement.scrollWidth>innerWidth")); await br.close()
        await alex(K+"meal",meal=mid,action="carry_over"); await alex(K+"start_week",week="2026-12-28"); w=await view(); m=[m for m in w["meals"] if m["title"]=="Shepherd's Pie" and m["day"]=="Sun"][0]; check("half and half moves with the dinner",[o["share"] for o in m["choices"][0]["options"]]==[.5,.5]); await no("changing what's already bought",type=K+"meal",meal=m["id"],action="pick",value={"group":"Meat","options":["Beef"]})
        await alex(K+"remove_line",recipe=SP["id"],line=vi,ingredient=ven); r=[r for r in (await alex(K+"export"))["result"]["recipes"] if r["name"]=="Shepherd's Pie"][0]; check("taking venison off leaves plain beef",not any("choice" in l for l in r["lines"]) and len(r["lines"])==vi)
    print("CHOICES ALL PASS" if ok else "CHOICES SOME FAILED")
asyncio.run(main())
'''
exec(compile(head+body,'choice_test','exec'))
