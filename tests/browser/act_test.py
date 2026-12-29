"""Acting on the family's word, as Duet, over the real MCP address, with the real recipes. Then everything it must not do."""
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

        W="2026-12-21"; N="2026-12-28"; SAY=dict(asked_by="Alex",their_words="yes do that")
        M=json.load(open("/tmp/merged.json")); assert (await alex(K+"import",file=M,replace=True))["success"]; v=await view(); picked=[m for m in v["meals"] if m["slot"]=="Confirmed"]; print("    picked:",[(m["day"],m["title"][:28]) for m in picked])
        async def plan(w=W): return {d["day"]:d for d in (await good("get_plan",week=w))["days"]}
        P=await plan(); name=lambda d,k="picked",p=None:[x["dinner"] for x in (p or P)[d][k]]
        await bad("changing a dinner without saying who asked","asked_by","change_dinners",changes=[{"do":"cooked","day":"Mon"}])
        await bad("approving without their words","their_words","approve_list",asked_by="Alex",list_code="x")
        # pick, and swap
        opt=name("Sun","options")[0]; a=await good("change_dinners",changes=[{"do":"pick","day":"Sun","recipe":opt}],**SAY); P=await plan(); check("picks an option for Sunday",name("Sun")==[opt],a["did"])
        o2=name("Sun","options")[0]; await good("change_dinners",changes=[{"do":"pick","day":"Sun","recipe":o2}],**SAY); P=await plan(); check("picking another swaps it",name("Sun")==[o2] and opt in name("Sun","options"))
        await bad("a dish that isn't an option, over a picked dinner","already has","change_dinners",changes=[{"do":"pick","day":"Sun","recipe":"Pancakes"}],**SAY)
        await bad("one wrong change stops all of them","read get_plan","change_dinners",changes=[{"do":"unpick","day":"Sun"},{"do":"cooked","day":"Sun","recipe":"Pancakes"}],**SAY)
        a=await good("change_dinners",changes=[{"do":"unpick","day":"Sun"},{"do":"pick","day":"Sun","recipe":"Venison Tacos","servings":4},{"do":"servings","day":"Sun","servings":6}],**SAY); P=await plan(); check("several at once, any recipe",name("Sun")==["Venison Tacos"],a["did"])
        await good("change_dinners",changes=[{"do":"move","day":"Sun","to_day":"Mon","recipe":"Venison Tacos"}],**SAY); P=await plan(); check("moves",("Venison Tacos" in name("Mon")) and not name("Sun")); await bad("two dinners that day: which one?","exactly one","change_dinners",changes=[{"do":"cooked","day":"Mon"}],**SAY); await good("change_dinners",changes=[{"do":"unpick","day":"Mon","recipe":"Venison Tacos"}],**SAY)
        # approve exactly what was shown
        g=await good("get_shopping_list"); check("the draft comes with its code and what to check",g["status"]=="not approved" and g["list_code"] and "check_first" in g and g["assumed_in_the_house"],(g["check_first"][:2],g["assumed_in_the_house"][:4]))
        await bad("a made-up code","isn't its code","approve_list",list_code="abc",**SAY); await bad("no code","give the list_code","approve_list",**SAY)
        await mon(K+"ingredient",ingredient=v["list"]["buy"][0]["ingredient"],changes={"have_it":True}); await bad("the list changed since they saw it","changed since","approve_list",list_code=g["list_code"],**SAY)
        g=await good("get_shopping_list"); a=await good("approve_list",list_code=g["list_code"],asked_by="Alex",their_words="looks good, approve it"); v=await view(); check("approved, with who and what they said",a["status"]=="approved" and a["buy"] and v["approval"]["by"]=="Alex, through Claude" and v["approval"]["words"]=="looks good, approve it",v["approval"])
        await bad("approving twice","already approved","approve_list",list_code=g["list_code"],**SAY)
        first=v["list"]["buy"][0]["ingredient"]; await mon(K+"ingredient",ingredient=first,changes={"have_it":True}); g=await good("get_shopping_list"); check("a later change needs a new yes",g["status"].startswith("changed") and "buy" not in g); await good("approve_list",take_back=True,**SAY); check("takes an approval back",(await view())["approval"] is None)
        # the situation of Dec 28: cook some, carry three, start the week, move them
        await bad("starting the week with dinners unsettled","picked but not marked cooked","start_week",week=N,**SAY); await bad("skipping ahead","Start the week of","start_week",week="2027-01-11",**SAY)
        days=[m["day"] for m in picked]; carry=days[-3:]; ch=[{"do":"carry_over" if d in carry else "cooked","day":d,**({} if d in carry else {"rating":"Make again"})} for d in days]; a=await good("change_dinners",changes=ch,**SAY); a=await good("start_week",week=N,asked_by="Alex",their_words="move the shopping week"); check("week started, three carried",a["week"]==N and len(a["carried_over"])==3,a)
        P=await plan(N); have=[(d,x) for d in P for x in P[d]["picked"]]; check("carried ones are already bought",len(have)==3 and all(x["already_bought"] for _,x in have)); check("21 ideas still there",sum(len(P[d]["options"]) for d in P)>=18)
        free=[d for d in("Mon","Tue","Wed","Thu") if not P[d]["picked"]][:1]; a=await good("change_dinners",changes=[{"do":"move","day":have[0][0],"recipe":have[0][1]["dinner"],"to_day":free[0]}],**SAY); check("a carried dinner moves to the day they said",(await plan(N))[free[0]]["picked"][0]["dinner"]==have[0][1]["dinner"],a["did"]); g=await good("get_shopping_list"); check("and isn't bought again",g.get("draft_to_talk_about_only")==[],g.get("draft_to_talk_about_only"))
        await bad("last week can't be changed any more","can be changed","change_dinners",week=W,changes=[{"do":"cooked","day":"Mon"}],**SAY)
        # favorites
        a=await good("set_recipe_list",recipe="Venison Tacos" if [r for r in M["recipes"] if r["name"]=="Venison Tacos"][0]["tier"]!="Favorites" else "Pancakes" if [r for r in M["recipes"] if r["name"]=="Pancakes"][0]["tier"]!="Favorites" else "Baklava",tier="Favorites",asked_by="Sam",their_words="put that one in favorites"); E=(await alex(K+"export"))["result"]; check("makes a Favorite",[r for r in E["recipes"] if r["name"]==a["recipe"]][0]["tier"]=="Favorites",a); await bad("Favorites through a correction","","correct_recipe",recipe="Baklava",details={"tier":"Favorites"})
        v=await view(); check("everything is written down",v["orders"][0]["asked_by"]=="Sam" and v["orders"][0]["words"]=="put that one in favorites" and len(v["orders"])>=8,[o["did"][:60] for o in v["orders"]][:12])
        for n in("delete_recipe","undo","edit_recipe","homeassistant__call_action"): o,d=await call(n); check("no such tool: "+n,not o and "not found" in d.lower())
        r=await flow("/api/config/config_entries/options/flow",eid,{"meal_row":3,"ai_changes":False}); await asyncio.sleep(2); o,d=await call("approve_list",list_code="x",**SAY); check("switch off: none of it",not o and "not found" in d.lower()); check("the record survives a reload",len((await view())["orders"])==len(v["orders"]))
        print("ACT ALL PASS" if ok else "ACT FAILED")
asyncio.run(main())
