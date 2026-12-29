import asyncio, json, aiohttp, subprocess, sys
U="http://localhost:8123"; ok=True; L="todo.family_meal_plan"
def check(n,c,x=""):
    global ok; ok&=bool(c); print(("PASS " if c else "FAIL ")+n,"" if c and not x else str(x)[:300])
class HA:
    async def open(self,s):
        self.s=s; t=json.load(open('/home/claude/private/tokens.json'))['alex']
        r=await s.post(U+"/auth/token",data={"client_id":U+"/","grant_type":"refresh_token","refresh_token":t["refresh_token"]}); self.t=(await r.json())["access_token"]; self.H={"Authorization":"Bearer "+self.t}
        self.w=await s.ws_connect(U+"/api/websocket",max_msg_size=0); await self.w.receive_json(); await self.w.send_json({"type":"auth","access_token":self.t}); await self.w.receive_json(); self.i=0; self.ev=[]; return self
    async def __call__(self,type,**k):
        self.i+=1; await self.w.send_json({"id":self.i,"type":type,**k})
        while True:
            m=await self.w.receive_json()
            if m["type"]=="event": self.ev.append(m["event"]); continue
            if m["id"]==self.i: return m
    async def svc(self,service,**d): return await self("call_service",domain="todo",service=service,service_data=d,**({"return_response":True} if service=="get_items" else {}))
    async def post(self,p,j): r=await self.s.post(U+p,headers=self.H,json=j); return await r.json()
    async def items(self): r=await self.svc("get_items",entity_id=L,status=["needs_action","completed"]); return r["result"]["response"][L]["items"]
    async def plan(self): return {i["due"][:10]:i["summary"] for i in await self.items()}
async def main():
    async with aiohttp.ClientSession() as s:
        h=await HA().open(s); K="family_kitchen/"; W="2026-12-21"
        f=await h.post("/api/config/config_entries/flow",{"handler":"family_hub"}); n=0
        while f.get("type")=="form" and n<12:
            data={}
            for x in f["data_schema"]:
                if x.get("required") and "default" not in x: print("needs",f["step_id"],x)
            if f["step_id"]=="notifications": pass
            f=await h.post("/api/config/config_entries/flow/"+f["flow_id"],data); n+=1
        check("Family Hub set up",f.get("type")=="create_entry",f.get("type") or f); await asyncio.sleep(3)
        f=await h.post("/api/config/config_entries/flow",{"handler":"local_todo"}); f=await h.post("/api/config/config_entries/flow/"+f["flow_id"],{"todo_list_name":"Family Meal Plan"}); await asyncio.sleep(2)
        st={x["entity_id"] for x in (await h("get_states"))["result"]}
        check("its meal list exists",L in st,[x for x in st if x.startswith("todo.")])
        e=[x for x in (await h("config_entries/get",domain="family_kitchen"))["result"]][0]["entry_id"]
        check("nothing sent until it's switched on",await h.plan()=={})
        # someone's own Monday dinner and a breakfast
        await h.svc("add_item",entity_id=L,item="Pizza at Grandma's",due_date="2026-12-21",description=json.dumps({"block":2}))
        await h.svc("add_item",entity_id=L,item="Pancakes",due_date="2026-12-22",description=json.dumps({"block":0}))
        async def options(d):
            f=await h.post("/api/config/config_entries/options/flow",{"handler":e}); r=await h.post("/api/config/config_entries/options/flow/"+f["flow_id"],d); await asyncio.sleep(5); return r
        r=await options({"calendar_list":L,"meal_row":3}); check("switched on",r.get("type")=="create_entry",r.get("type"))
        its=await h.items(); by={}
        for i in its: by.setdefault(i["due"][:10],[]).append(i["summary"])
        check("dinners are there under the recipes' own names",by.get("2026-12-23")==["Lemon Chicken Orzo Soup with Spinach"] and by.get("2026-12-26",[""])[0].startswith("Venison Roast"),by)
        check("own Monday dinner left alone",by["2026-12-21"]==["Pizza at Grandma's"]); check("breakfast untouched, dinner beside it",sorted(by["2026-12-22"])==["Creamy Tuscan Chicken Soup","Pancakes"]); check("open Sunday is empty","2026-12-27" not in by)
        d=json.loads([i for i in its if i["due"].startswith("2026-12-23")][0]["description"]); check("in the dinner row, with servings",(d["block"],d["servings"])==(2,6),d)
        await h(K+"subscribe",week=W); v=h.ev[-1] if h.ev else None
        await h(K+"ingredients"); v=h.ev[-1]; check("Dinners page says Monday is taken",[(t["date"],t["title"]) for t in v["calendar"]["taken"]]==[("2026-12-21","Pizza at Grandma's")],v["calendar"])
        ids={m["title"]:m["id"] for m in v["meals"]}
        await h(K+"meal",meal=ids["Gumbo"],action="confirm"); await asyncio.sleep(4); p=await h.plan(); check("swapping updates the same day",p["2026-12-24"]=="Gumbo" and len(await h.items())==len(its))
        await h(K+"meal",meal=ids["Gumbo"],action="put_back"); await asyncio.sleep(4); check("taking it off removes it","2026-12-24" not in await h.plan())
        await h(K+"meal",meal=ids["Lemon Chicken Orzo Soup with Spinach"],action="carry_over"); await asyncio.sleep(4); check("a dinner moving to next week leaves its day","2026-12-23" not in await h.plan())
        # edited and moved on the calendar, the way its editor writes it
        it=[i for i in await h.items() if i["due"].startswith("2026-12-26")][0]
        await h.svc("update_item",entity_id=L,item=it["uid"],rename="Something else",due_date="2026-12-25",description=json.dumps({"block":2}))
        r=await h(K+"add_meal",week=W,day="Sun"); await asyncio.sleep(4); by={}
        for i in await h.items(): by.setdefault(i["due"][:10],[]).append(i["summary"])
        check("an edit on the calendar is put right at the next change",by["2026-12-26"][0].startswith("Venison Roast") and by["2026-12-25"]==["Venison Tacos"] and by["2026-12-27"]==["Leftovers"],by)
        # own dinner removed: ours takes the day
        await h.svc("remove_item",entity_id=L,item="Pizza at Grandma's"); await h(K+"start_week",week="2026-12-28"); await asyncio.sleep(4); by=await h.plan()
        check("next week: old week kept, moved dinner on its new day",by.get("2026-12-26","").startswith("Venison Roast") and by.get("2026-12-30")=="Lemon Chicken Orzo Soup with Spinach",by)
        before=sorted((i["due"],i["summary"]) for i in await h.items())
        r=await s.post(U+f"/api/config/config_entries/entry/{e}/reload",headers=h.H); await asyncio.sleep(5); check("a reload adds nothing twice",sorted((i["due"],i["summary"]) for i in await h.items())==before)
        json.dump(before,open('/home/claude/private/before.json','w'))
        if "--off" in sys.argv:
            await options({"meal_row":3}); left=[i["summary"] for i in await h.items()]; check("switching off removes only what it sent",left==["Pancakes"],left)
            await options({"calendar_list":L,"meal_row":3})
    print("ALL PASS" if ok else "SOME FAILED")
asyncio.run(main())
