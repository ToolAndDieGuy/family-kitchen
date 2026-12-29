"""Set up the throwaway HA, load the real data, exercise every command, leave it running for screenshots."""
import asyncio, json, secrets, sys, aiohttp
URL="http://localhost:8123"; CID=URL+"/"; ok=True
def check(n,c,x=""):
    global ok; ok&=bool(c); print(("PASS " if c else "FAIL ")+n, x if not c or x else "")
async def main():
    async with aiohttp.ClientSession() as s:
        async def token(code):
            r=await s.post(URL+"/auth/token",data={"client_id":CID,"grant_type":"authorization_code","code":code}); return await r.json()
        async def login(u,p):
            r=await s.post(URL+"/auth/login_flow",json={"client_id":CID,"handler":["homeassistant",None],"redirect_uri":CID}); f=await r.json()
            r=await s.post(URL+"/auth/login_flow/"+f["flow_id"],json={"client_id":CID,"username":u,"password":p}); return await token((await r.json())["result"])
        pw=secrets.token_hex(12)
        r=await s.post(URL+"/api/onboarding/users",json={"client_id":CID,"name":"Alex","username":"alex","password":pw,"language":"en"})
        t=await token((await r.json())["auth_code"]); H={"Authorization":"Bearer "+t["access_token"]}
        for step in("core_config","analytics","integration"):
            await s.post(URL+"/api/onboarding/"+step,headers=H,json={"client_id":CID,"redirect_uri":CID} if step=="integration" else {})
        class WS:
            async def open(self,tok):
                self.w=await s.ws_connect(URL+"/api/websocket",max_msg_size=0); await self.w.receive_json(); await self.w.send_json({"type":"auth","access_token":tok}); assert (await self.w.receive_json())["type"]=="auth_ok"; self.i=0; self.ev=[]; return self
            async def __call__(self,type,**k):
                self.i+=1; await self.w.send_json({"id":self.i,"type":type,**k})
                while True:
                    m=await self.w.receive_json()
                    if m["type"]=="event": self.ev.append(m["event"]); continue
                    if m["id"]==self.i: return m
        alex=await WS().open(t["access_token"])
        async def flow(d):
            r=await s.post(URL+"/api/config/config_entries/flow",headers=H,json={"handler":d}); f=await r.json()
            if f.get("type")=="form": r=await s.post(URL+"/api/config/config_entries/flow/"+f["flow_id"],headers=H,json={}); f=await r.json()
            return f
        r=await alex("family_kitchen/recipe",recipe="x"); check("nothing there before setup",not r["success"])
        f=await flow("family_kitchen"); check("set up",f.get("type")=="create_entry",f.get("type")); entry=f["result"]["entry_id"]
        u=(await alex("config/auth/create",name="Sam",group_ids=["system-users"]))["result"]["user"]["id"]
        await alex("config/auth_provider/homeassistant/create",user_id=u,username="sam",password=pw)
        mt=await login("sam",pw); mon=await WS().open(mt["access_token"])
        K="family_kitchen/"; F=json.load(open("/home/claude/private/kitchen_import.json")); W="2026-12-21"
        r=await mon(K+"import",file=F); check("Sam can't load a file",r["error"]["code"]=="unauthorized")
        r=await mon(K+"export"); check("Sam can't save the whole file",r["error"]["code"]=="unauthorized")
        bad=json.loads(json.dumps(F)); bad["recipes"][5]["lines"][0]["ingredient"]="nope"
        r=await alex(K+"import",file=bad); check("broken file refused",not r["success"],r["error"]["message"])
        r=await alex(K+"import",file={"format":"x"}); check("wrong file refused",not r["success"])
        r=await alex(K+"import",file=F); check("real file loaded",r["success"] and r["result"]=={"recipes":95,"ingredients":256,"meals":46},r.get("result"))
        r=await alex(K+"import",file=F); check("second load refused",not r["success"])
        await mon(K+"subscribe",week=W); 
        async def view(ws=mon):
            await ws(K+"recipe",recipe=F["recipes"][0]["id"]); return ws.ev[-1]
        v=await view(); L=v["list"]; notion="Baby spinach 2|Carrots 1|Celery 1|Chicken breast 2|Chicken broth, low-sodium 3|Cream cheese, light 1|Fresh dill 1|Fresh thyme 1|Garlic 1|Green onions 1|Heavy cream 1|High-protein noodles 1|Lemon 1|Malted milk powder 1|Mozzarella, shredded 1|Orzo 1|Parmesan, grated 1|Red wine 1|Rigatoni 1|Shallots 4|Sun-dried tomatoes 1|Yellow onions 1".split("|")
        check("list equals Notion's 22 lines and package counts",sorted(notion)==sorted(f"{l['name']} {l['packages']}" for l in L["buy"]))
        r=await mon(K+"approve",week=W,fingerprint="stale"); check("approving a list you didn't see is refused",not r["success"],r["error"]["message"])
        r=await mon(K+"approve",week=W,fingerprint=L["fingerprint"]); check("Sam approves",r["success"]); v=await view(); check("approval names Sam, no changes",v["approval"]["by"]=="Sam" and v["approval"]["changes"]==[])
        ids={m["title"]:m["id"] for m in v["meals"]}
        g=ids["Gumbo"]; await alex(K+"meal",meal=g,action="confirm"); v=await view()
        th=[m["title"] for m in v["meals"] if m["day"]=="Thu" and m["slot"]=="Confirmed"]; check("picking Gumbo swaps Thursday",th==["Gumbo"],th)
        check("approval shows what changed",len(v["approval"]["changes"])>5,v["approval"]["changes"][:3])
        noodles=[m for m in v["meals"] if m["title"].startswith("15-Minute")][0]; check("swapped dinner goes back to its effort",noodles["slot"]=="Low")
        await alex(K+"meal",meal=noodles["id"],action="confirm"); v=await view(); check("swapping back restores the approved list",v["approval"]["changes"]==[] and v["list"]["fingerprint"]==L["fingerprint"])
        r=await alex(K+"add_meal",week=W,day="Thu"); lid=r["result"]; v=await view(); check("leftovers replace Thursday's dinner",[m["title"] for m in v["meals"] if m["day"]=="Thu" and m["slot"]=="Confirmed"]==["Leftovers"])
        await alex(K+"meal",meal=noodles["id"],action="confirm"); v=await view(); check("picking a dinner removes the leftovers night",lid not in [m["id"] for m in v["meals"]] and v["approval"]["changes"]==[])
        noserv=[r for r in F["recipes"] if r["name"]=="Mostaccioli"][0]["id"]
        r=await alex(K+"add_meal",week=W,day="Sun",recipe=noserv); mid=r["result"]; v=await view(); check("recipe without servings is a problem",[p["kind"] for p in v["list"]["problems"]]==["no_servings"])
        r=await alex(K+"approve",week=W,fingerprint=v["list"]["fingerprint"]); check("problem blocks approval",not r["success"],r["error"]["message"])
        r=await alex(K+"edit_recipe",recipe=noserv,changes={"servings":6}); v=await view(); check("filling in servings clears it",v["list"]["problems"]==[])
        for x in (0,-1): r=await alex(K+"edit_recipe",recipe=noserv,changes={"servings":x}); check(f"servings {x} refused",not r["success"])
        await alex(K+"meal",meal=mid,action="put_back"); v=await view(); check("taking an added dinner off removes it",mid not in [m["id"] for m in v["meals"]] and v["approval"]["changes"]==[])
        sp=[l for l in L["buy"] if l["name"]=="Baby spinach"][0]["ingredient"]
        await mon(K+"ingredient",ingredient=sp,changes={"on_hand":2}); v=await view(); check("2 oz of spinach on hand saves a bag",[l["packages"] for l in v["list"]["buy"] if l["ingredient"]==sp]==[1])
        await mon(K+"ingredient",ingredient=sp,changes={"on_hand":None,"package_size":10}); v=await view(); l=[l for l in v["list"]["buy"] if l["ingredient"]==sp][0]; check("new package size changes the label too",(l["packages"],l["package"])==(1,"package of 10 oz"),l["package"])
        await mon(K+"ingredient",ingredient=sp,changes={"package_size":5,"package":"5 oz bag"})
        so=ids["⏭️ x"] if "⏭️ x" in ids else ids["Creamy Tuscan Chicken Soup"]
        await alex(K+"meal",meal=so,action="carry_over"); r=await alex(K+"start_week",week="2026-12-28"); check("soup moves to next week",r["result"]==["Creamy Tuscan Chicken Soup"],r.get("result"))
        r=await alex(K+"start_week",week="2026-12-28"); check("same week can't start twice",not r["success"])
        await mon(K+"subscribe",week="2026-12-28"); v=await view(); check("moved dinner buys nothing",v["list"]["buy"]==[] and v["meals"][0]["already_bought"] and v["list"]["problems"]==[])
        r=await alex(K+"start_week",week="2026-12-29"); check("weeks start on Monday",not r["success"])
        r=await alex(K+"export"); E=r["result"]; check("saved copy has everything",(len(E["recipes"]),len(E["ingredients"]),len(E["meals"]))==(95,256,47))
        r=await alex(K+"import",file=E,replace=True); check("saved copy loads again",r["success"]); r=await alex(K+"export"); check("and comes out identical",r["result"]==E)
        r=await s.post(URL+f"/api/config/config_entries/entry/{entry}/reload",headers=H); v=(await alex(K+"export"))["result"]; check("survives a reload",v==E)
        r=await alex(K+"import",file=F,replace=True)
        T=json.load(open("/home/claude/family-kitchen-steps.json")); b4=(await alex(K+"export"))["result"]
        r=await mon(K+"import",file=T); check("Sam can't add text",not r["success"])
        x=json.loads(json.dumps(T)); x["recipes"][3]["steps"]=[1]; r=await alex(K+"import",file=x); check("bad text file refused",not r["success"],r["error"]["message"]); check("and nothing changed",(await alex(K+"export"))["result"]==b4)
        r=await alex(K+"import",file=T); check("text added to 95",r.get("result")=={"text":95},r.get("result"))
        af=(await alex(K+"export"))["result"]; strip=lambda e:[{k:v for k,v in q.items() if k not in("about","written","steps","notes")} for q in e["recipes"]]
        check("amounts and servings untouched",strip(af)==strip(b4)); check("dinners, ingredients, week untouched",all(af[k]==b4[k] for k in("meals","ingredients","approvals","shopping_week"))); check("every recipe has steps",all(q["steps"] and q["written"] for q in af["recipes"]))
        # Missing ingredients
        r=await alex(K+"import",file=T); rid={q["name"]:q["id"] for q in F["recipes"]}; pot=rid["Slow Cooker Venison Mississippi Pot Roast"]
        v=await view(alex) if alex.ev else None
        await alex(K+"subscribe",week=W); v=await view(alex); check("six recipes have something to add",sum(1 for q in v["recipes"] if q["missing"])==6,[q["name"] for q in v["recipes"] if q["missing"]])
        pid=[m["id"] for m in v["meals"] if m["title"].startswith("Slow Cooker Venison")][0]; fp=v["list"]["fingerprint"]
        await alex(K+"meal",meal=pid,action="confirm"); v=await view(alex); check("grocery page warns about the dill",[n["missing"] for n in v["list"]["notices"]]==[["1 tsp dried dill"]],v["list"]["notices"]); check("a notice doesn't block approval",v["list"]["problems"]==[])
        new={"name":"Dried dill","category":"Spices & baking","unit":"tsp","package_size":10,"package":"0.5 oz jar"}
        r=await mon(K+"add_line",recipe=pot,qty=1,wording="1 tsp dried dill",new=new); check("Sam adds dried dill",r["success"],r.get("error")); v=await view(alex)
        l=[x for x in v["list"]["buy"] if x["name"]=="Dried dill"]; check("and it's on the list",l and (l[0]["packages"],l[0]["package"])==(1,"0.5 oz jar")); check("the warning is gone",v["list"]["notices"]==[])
        r=await alex(K+"add_line",recipe=pot,qty=1,new={**new,"name":"dried  DILL"}); check("same name refused",not r["success"],r["error"]["message"])
        for bad in ({"qty":0,"new":{**new,"name":"x"}},{"qty":1,"ingredient":"nope"},{"qty":1},{"qty":1,"new":{**new,"name":"y","unit":"furlong"}}): r=await alex(K+"add_line",recipe=pot,**bad); check("bad line refused",not r["success"],r["error"]["message"][:80])
        q=(await alex(K+"recipe",recipe=pot))["result"]; n=len(q["lines"])-1; iid=q["lines"][n]["ingredient"]
        r=await alex(K+"remove_line",recipe=pot,line=n-1,ingredient=iid); check("stale line refused",not r["success"],r["error"]["message"])
        r=await alex(K+"remove_line",recipe=pot,line=n,ingredient=iid); v=await view(alex); check("taking it off brings the warning back",len(v["list"]["notices"])==1)
        r=await alex(K+"ignore_missing",recipe=pot,wording="1 tsp dried dill"); v=await view(alex); check("“Not needed” clears it",v["list"]["notices"]==[])
        r=await alex(K+"import",file=F,replace=True); r=await alex(K+"import",file=T)
        dash=lambda t: {"type":"custom:family-kitchen-"+t+"-card"}
        await alex("lovelace/dashboards/create",url_path="family-hub",title="Family Hub",mode="storage",show_in_sidebar=True)
        r=await alex("lovelace/config/save",url_path="family-hub",config={"views":[{"title":t.title(),"path":t,"type":"panel","cards":[dash(t)]} for t in("dinners","groceries","recipes")]}); check("dashboard saved",r["success"])
        json.dump({"alex":t,"sam":mt},open("/home/claude/private/tokens.json","w"))
    print("ALL PASS" if ok else "SOME FAILED")
asyncio.run(main())
