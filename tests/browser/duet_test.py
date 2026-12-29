"""A whole week as Duet, over the real MCP address, with the real recipes. Then everything it must not do."""
import asyncio, json, secrets, aiohttp
URL="http://localhost:8123"; CID=URL+"/"; ok=True; K="family_kitchen/"
def check(n,c,x=""):
    global ok; ok&=bool(c); print(("PASS " if c else "FAIL ")+n, x if (not c or x) else "")
T=json.load(open("/home/claude/private/tokens.json"))
async def main():
    async with aiohttp.ClientSession() as s:
        async def fresh(t): r=await s.post(URL+"/auth/token",data={"client_id":CID,"grant_type":"refresh_token","refresh_token":t["refresh_token"]}); return (await r.json())["access_token"]
        tok=await fresh(T["alex"]); H={"Authorization":"Bearer "+tok}
        class WS:
            async def open(self,tok):
                self.w=await s.ws_connect(URL+"/api/websocket",max_msg_size=0); await self.w.receive_json(); await self.w.send_json({"type":"auth","access_token":tok}); await self.w.receive_json(); self.i=0; self.ev=[]; return self
            async def __call__(self,type,**k):
                self.i+=1; await self.w.send_json({"id":self.i,"type":type,**k})
                while True:
                    m=await self.w.receive_json()
                    if m["type"]=="event": self.ev.append(m["event"]); continue
                    if m["id"]==self.i: return m
        alex=await WS().open(tok); mon=await WS().open(await fresh(T["sam"]))
        async def flow(path,h,d):
            r=await s.post(URL+path,headers=H,json={"handler":h}); f=await r.json()
            if f.get("type")=="form": r=await s.post(URL+path+"/"+f["flow_id"],headers=H,json=d); f=await r.json()
            return f
        print("mcp_server:",(await flow("/api/config/config_entries/flow","mcp_server",{})).get("type"))
        pw=secrets.token_hex(12); u=(await alex("config/auth/create",name="Claude",group_ids=["system-admin"]))["result"]["user"]["id"]
        await alex("config/auth_provider/homeassistant/create",user_id=u,username="claude",password=pw)
        r=await s.post(URL+"/auth/login_flow",json={"client_id":CID,"handler":["homeassistant",None],"redirect_uri":CID}); f=await r.json()
        r=await s.post(URL+"/auth/login_flow/"+f["flow_id"],json={"client_id":CID,"username":"claude","password":pw}); code=(await r.json())["result"]
        r=await s.post(URL+"/auth/token",data={"client_id":CID,"grant_type":"authorization_code","code":code}); ct=(await r.json())["access_token"]
        async def rpc(m,p=None):
            r=await s.post(URL+"/api/mcp/family_kitchen",headers={"Authorization":"Bearer "+ct,"Accept":"application/json, text/event-stream"},json={"jsonrpc":"2.0","id":1,"method":m,"params":p or {}}); return (await r.json(content_type=None)).get("result")
        async def call(n,**a):
            r=await rpc("tools/call",{"name":n,"arguments":a}); t=r["content"][0]["text"]
            return (False,t) if r.get("isError") else (True,json.loads(t))
        async def good(n,**a):
            o,d=await call(n,**a)
            if not o: check(n+" works",False,d); return {}
            return d
        async def bad(label,has,n,**a):
            b=(await alex(K+"export"))["result"]; o,d=await call(n,**a); e=(await alex(K+"export"))["result"]
            check("refused: "+label,not o and has.lower() in str(d).lower() and b==e,str(d)[:230])
        eid=[e for e in (await alex("config_entries/get"))["result"] if e["domain"]=="family_kitchen"][0]["entry_id"]
        tools=[t["name"] for t in (await rpc("tools/list"))["tools"]]
        READ=["check_connection","get_plan","find_recipes","get_recipe","find_ingredients","get_shopping_list","get_research_queue"]; WRITE=["add_recipe","correct_recipe","suggest_dinners","change_dinners","start_week","set_recipe_list","approve_list","shop_for_recipes","record_store_research","set_brand","report_cart"]
        check("switch is off to begin with: only reading",tools==READ,tools)
        o,d=await call("add_recipe",name="x",ingredients=[{"wording":"1 egg"}]); check("adding can't be called while it's off",not o,d[:90])
        r=await flow("/api/config/config_entries/options/flow",eid,{"meal_row":3,"ai_changes":True}); await asyncio.sleep(2)
        L=(await rpc("tools/list"))["tools"]; check("switched on: eighteen tools, no more",[t["name"] for t in L]==READ+WRITE); check("none marked destructive, readers marked read-only",all(not t["annotations"]["destructiveHint"] and t["annotations"]["readOnlyHint"]==(t["name"] in READ) for t in L))
        print("     tool text sent to the app: about",len(json.dumps(L))//4,"tokens")
        async def view(ws=alex,w=None):
            await ws(K+"subscribe",**({"week":w} if w else {})); await ws("get_config"); return ws.ev[-1]
        # Reading
        c=await good("check_connection"); check("signed in as Claude, may change",c["signed_in_as"]=="Claude" and c["may_make_changes"])
        p=await good("get_plan"); check("plan has 7 days and this week's picks",len(p["days"])==7 and p["days"][1]["picked"][0]["dinner"]=="Creamy Tuscan Chicken Soup",p["nights_without_a_dinner"])
        a=await good("find_recipes"); check("all 95 recipes",a["count"]==95,f"{len(json.dumps(a))//4} tokens")
        a=await good("find_recipes",search="venison",meal_type="Dinner",with_ingredients=True); check("venison dinners",a["count"]>=6 and all("ingredients" in r for r in a["recipes"]),a["count"])
        a=await good("get_recipe",recipe="slow cooker venison mississippi pot roast"); check("a recipe in full, with its problem named","dried dill" in str(a["to_fix"]),a["to_fix"])
        await bad("a name that's nearly right","close names","get_recipe",recipe="Venison Mississippi Pot Roast")
        a=await good("find_ingredients",search="cheddar"); check("cheddars",a["count"]>=1,[i["item"] for i in a["ingredients"]])
        g=await good("get_shopping_list"); check("no approval: nothing to shop from",g["status"]=="not approved" and "buy" not in g and len(g["draft_to_talk_about_only"])==22)
        # Adding
        N=dict(name="Test Skillet Beef & Peppers",servings=4,effort="Low",protein="Beef",total_time="30 min",about="A quick skillet.",steps=["Brown the beef over medium-high heat, 8 minutes.","Add the rest and simmer 10 minutes."],source="Card box",
          ingredients=[{"wording":"# Skillet"},{"wording":"1 1/2 lb ground beef","item":"Ground beef, 90% lean"},{"wording":"2 garlic cloves, minced","item":"Garlic"},{"wording":"8 oz shredded cheddar","item":"cheddar, shredded"},{"wording":"2 tsp zaatar","item":"Za'atar"},{"wording":"1/2 cup water"}],
          new_items=[{"name":"Za'atar","aisle":"Spices & baking","unit":"tsp","package":"2 oz jar","package_holds":20,"always_in_the_house":True}])
        v=lambda **k:{**json.loads(json.dumps(N)),**k}
        await bad("unknown ingredient","no ingredient is called","add_recipe",**v(new_items=[]))
        x=v(); x["new_items"][0]["name"]="Garlics"; x["ingredients"][4]["item"]="Garlics"; await bad("near-duplicate ingredient","looks like garlic","add_recipe",**x)
        x=v(); x["new_items"][0].update(unit="oz",package_holds=16); await bad("label and amount disagree","package_holds says 16","add_recipe",**x)
        x=v(); x["ingredients"][3]={"wording":"2 cups shredded cheddar","item":"Cheddar, shredded"}; await bad("cups into ounces without an amount","give qty in oz","add_recipe",**x)
        await bad("name already used","already in the recipe book","add_recipe",**v(name="gumbo"))
        await bad("no ingredients","","add_recipe",**v(ingredients=[])); await bad("zero servings","more than zero","add_recipe",**v(servings=0)); await bad("asking for Favorites","tier","add_recipe",**v(tier="Favorites"))
        await bad("a script as the link","web address","add_recipe",**v(source_link="javascript:alert(1)"))
        a=await good("add_recipe",**N); check("recipe added with nothing to fix",a.get("to_fix")==[],a.get("to_fix")); check("amounts worked out by Home Assistant",[(l["item"],l["qty"]) for l in a["shopping_lines"]]==[("Ground beef, 90% lean",1.5),("Garlic",2),("Cheddar, shredded",8),("Za'atar",2)],a["shopping_lines"])
        await bad("adding it twice","already in the recipe book","add_recipe",**N)
        E=(await alex(K+"export"))["result"]; R={r["name"]:r for r in E["recipes"]}; I={i["name"]:i for i in E["ingredients"]}
        n=R[N["name"]]; check("in To try, marked as not checked",n["tier"]=="To try" and n["review"]["new"] and n["review"]["by"]=="Claude"); check("new staple isn't assumed to be in the house",I["Za'atar"]["staple"] and not I["Za'atar"]["have_it"])
        a=await good("add_recipe",name="Test Misread",ingredients=[{"wording":"8 oz shredded cheddar","item":"Cheddar, shredded","qty":80},{"wording":"2 lb chicken thighs"}]); check("wrong amount, forgotten item and no servings all come back",len(a["to_fix"])==3,a["to_fix"])
        # Correcting
        PR="Slow Cooker Venison Mississippi Pot Roast"; b4=[r for r in E["recipes"] if r["name"]==PR][0]; g1=await good("get_recipe",recipe=PR); l1=g1["shopping_lines"][0]
        await bad("line that moved","read the recipe again","correct_recipe",recipe=PR,change_lines=[{"line":2,"item":l1["item"],"qty":1}]); await bad("nothing to change","nothing would change","correct_recipe",recipe=PR,details={"servings":g1["servings"]})
        await bad("half good, half bad","","correct_recipe",recipe=PR,details={"servings":9},remove_lines=[{"line":99,"item":"x"}])
        a=await good("correct_recipe",recipe=PR,details={"servings":6},change_lines=[{"line":1,"item":l1["item"],"qty":l1["qty"]*2}],add_ingredients=[{"wording":"1 tsp dried dill","item":"Dried dill"}],new_items=[{"name":"Dried dill","aisle":"Spices & baking","unit":"tsp","package":"jar","package_holds":30}])
        now=[r for r in (await alex(K+"export"))["result"]["recipes"] if r["name"]==PR][0]; check("change is described for people",len(now["review"]["what"])==3,now["review"]["what"]); check("the dill warning is gone","dill" not in str(a["to_fix"]),a["to_fix"]); check("ingredient list isn't doubled",now["written"].count("1 tsp dried dill")==1)
        await mon(K+"edit_recipe",recipe=b4["id"],changes={"servings":5}); r=await mon(K+"review",recipe=b4["id"],action="undo"); af=[r for r in (await alex(K+"export"))["result"]["recipes"] if r["name"]==PR][0]
        check("Sam undoes it; her own servings stay",r["success"] and af["lines"]==b4["lines"] and af["written"]==b4["written"] and af["servings"]==5 and "review" not in af); await alex(K+"edit_recipe",recipe=b4["id"],changes={"servings":b4["servings"]})
        # Suggesting
        NW="2026-12-28"; before=await good("get_plan"); 
        await bad("a day that's over","already passed","suggest_dinners",week="2026-12-21",dinners=[{"day":"Mon","recipe":"Gumbo"}]); await bad("not a Monday","starts on 2026-12-28","suggest_dinners",week="2026-12-30",dinners=[{"day":"Mon","recipe":"Gumbo"}])
        await bad("four for one day","3 is the most","suggest_dinners",week=NW,dinners=[{"day":"Mon","recipe":r} for r in("Gumbo","Best Beer Chili","Fried Rice","French Onion Soup")]); await bad("a year ahead","from 2026-12-21 to","suggest_dinners",week="2027-12-27",dinners=[{"day":"Mon","recipe":"Gumbo"}])
        a=await good("suggest_dinners",week=NW,dinners=[{"day":"Mon","recipe":N["name"],"why":"Uses the cheddar"},{"day":"Mon","recipe":"Gumbo"},{"day":"Tue","recipe":"Test Misread"},{"day":"Wed","recipe":"Fried Rice"}]); check("a recipe with problems is named",list(a["recipes_to_fix"])==["Test Misread"])
        a=await good("suggest_dinners",week=NW,dinners=[{"day":"Mon","recipe":N["name"],"why":"Uses the cheddar"},{"day":"Mon","recipe":"Best Beer Chili"}]); p=await good("get_plan",week=NW); check("new options replace that day's, other days stay",{o["dinner"] for o in p["days"][0]["options"]}=={N["name"],"Best Beer Chili"} and [len(d["options"]) for d in p["days"]]==[2,1,1,0,0,0,0]); check("nothing is picked by suggesting",not any(d["picked"] for d in p["days"])); check("this week untouched",await good("get_plan")==before)
        w=await view(); check("Dinners page offers next week's ideas",w["next_week_ideas"]==4,w["next_week_ideas"])
        await alex(K+"start_week",week=NW); w=await view(); mid=[m["id"] for m in w["meals"] if m["title"]==N["name"]][0]; await mon(K+"meal",meal=mid,action="confirm")
        a=await good("suggest_dinners",week=NW,dinners=[{"day":"Mon","recipe":"Gumbo"}]); p=await good("get_plan",week=NW); check("suggesting again leaves the picked dinner",[m["dinner"] for m in p["days"][0]["picked"]]==[N["name"]] and [o["dinner"] for o in p["days"][0]["options"]]==["Gumbo"])
        w=await view(); check("Groceries says nobody checked the recipe",w["list"]["notices"][0]["review"]["by"]=="Claude"); r=await alex(K+"review",recipe=n["id"],action="undo"); check("a picked recipe can't vanish",not r["success"],r["error"]["message"])
        # Cart
        await bad("a cart before approval","not approved","report_cart",items=[{"item":"Garlic","product":"Garlic","size":"each","count":1}])
        r=await mon(K+"approve",week=NW,fingerprint=w["list"]["fingerprint"]); g=await good("get_shopping_list"); check("approved by Sam, list to shop from",g["status"]=="approved" and g["approved_by"]=="Sam",[(b["item"],b["packages"],b["package"]) for b in g["buy"]])
        items=[{"item":b["item"],"product":"Meijer "+b["item"],"size":b["package"],"count":b["packages"]} for b in g["buy"]]
        a=await good("report_cart",items=items); check("a right cart matches",a["matches"]==a["of"]==len(items) and a["to_fix"]==[],a)
        x=json.loads(json.dumps(items)); by={i["item"]:i for i in x}; beef=[i for i in by if "beef" in i.lower()][0]; by[beef].update(size="1 lb",count=1); by["Cheddar, shredded"].update(size="16 oz bag",count=2); by["Za'atar"].update(count=0,note="Out of stock"); x.append({"item":"Cookies","product":"Oreo","size":"14 oz","count":1})
        a=await good("report_cart",items=x); f={q["item"]:q["problem"] for q in a["to_fix"]}; check("short, too much and missing are all caught",set(f)=={beef,"Cheddar, shredded","Za'atar"},f); check("the extra is named",a["not_on_the_list"][0]["name"]=="Cookies")
        by["Cheddar, shredded"].update(count=1); a=await good("report_cart",items=x); w=await view(); l=[q for q in w["cart"]["lines"] if q["name"]=="Cheddar, shredded"][0]; check("one 16 oz bag is flagged as much bigger",l["status"]=="over",l["text"])
        import os
        if os.environ.get("STOP"):
            await good("correct_recipe",recipe=PR,details={"servings":6},change_lines=[{"line":1,"item":l1["item"],"wording":"2 1/4 tsp dried parsley"}],add_ingredients=[{"wording":"1 tsp dried dill","item":"Dried dill"}])
            await good("suggest_dinners",week="2027-01-04",dinners=[{"day":"Mon","recipe":"Gumbo"},{"day":"Tue","recipe":"Fried Rice"}])
            x[1].update(size="1.25 lb",count=2); await good("report_cart",items=x); return print("STOPPED",ok)
        r=await mon(K+"learn_size",week=NW,ingredient=l["ingredient"]); g2=await good("get_shopping_list"); check("keeping a size doesn't undo this week's approval",r["success"] and g2["status"]=="approved")
        json.dump({"claude":None},open("/home/claude/private/duet_state.json","w"))
        await mon(K+"ingredient",ingredient=[q["ingredient"] for q in w["list"]["buy"] if q["name"]=="Garlic"][0],changes={"have_it":True}) if any(q["name"]=="Garlic" for q in w["list"]["buy"]) else await mon(K+"ingredient",ingredient=l["ingredient"],changes={"have_it":True})
        g=await good("get_shopping_list"); check("list changed after approval: stop shopping",g["status"].startswith("changed") and "buy" not in g,g.get("changes")); w=await view(); check("and the old cart is marked as old",w["cart"]["old"])
        await bad("a cart for a changed list","changed since","report_cart",items=items)
        # What it must never do
        for n in("approve","confirm_dinner","delete_recipe","homeassistant__call_action","family_kitchen/approve","set_photo","review"): o,d=await call(n); check("no such tool: "+n,not o and "not found" in d.lower(),d[:70])
        for k,val in(("tier","Favorites"),("batch","Scale to us"),("photo","x"),("review",None)): await bad("sneaking in "+k,"","correct_recipe",recipe="Gumbo",details={k:val})
        # Survives, and people finish it
        E=(await alex(K+"export"))["result"]; await s.post(URL+f"/api/config/config_entries/entry/{eid}/reload",headers=H); await asyncio.sleep(1); check("all of it survives a reload",(await alex(K+"export"))["result"]==E); r=await alex(K+"import",file=E,replace=True); E2=(await alex(K+"export"))["result"]; d=[(k,[(a.get("name") or a.get("title"),{q:(a.get(q,"-"),b.get(q,"-")) for q in a.keys()|b.keys() if a.get(q,"-")!=b.get(q,"-")}) for a,b in zip(E[k],E2[k]) if a!=b] if isinstance(E[k],list) else "") for k in E if E[k]!=E2[k]]; check("and saving and loading",E2==E,str(d)[:500])
        mis=[r["id"] for r in E["recipes"] if r["name"]=="Test Misread"][0]; r=await mon(K+"review",recipe=mis,action="undo"); E=(await alex(K+"export"))["result"]; check("Sam removes the bad recipe and its suggestion",r["success"] and not any(m.get("recipe")==mis for m in E["meals"]) and len(E["recipes"])==96)
        await alex(K+"start_week",week="2027-01-04"); E=(await alex(K+"export"))["result"]; c=[i for i in E["ingredients"] if i["name"]=="Cheddar, shredded"][0]; check("the kept size is used the week after",(c["package_size"],c["package"],c["size_checked"])==(16,"16 oz bag",True) and E["sizes"]=={})
    print("DUET ALL PASS" if ok else "DUET SOME FAILED")
asyncio.run(main())
