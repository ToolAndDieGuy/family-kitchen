import asyncio, json, shots, sys, types, importlib
from playwright.async_api import async_playwright
p=types.ModuleType('fk');p.__path__=['/home/claude/family-kitchen/custom_components/family_kitchen'];sys.modules['fk']=p; rules=importlib.import_module('fk.rules')
ok=True
def check(n,c,x=""):
    global ok; ok&=bool(c); print(("PASS " if c else "FAIL ")+n,str(x)[:900])
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"]); g=await shots.ctx(b,"alex",1920,1080,dark=True)
        await shots.go(g,"recipes","family-kitchen-recipes-card"); g.set_default_timeout(60000)
        ws=lambda **k: g.evaluate("async m=>{try{return {ok:1,r:await document.querySelector('home-assistant').hass.callWS(m)}}catch(e){return {ok:0,e:e.message||e.code}}}",k)
        K=json.load(open('kitchen_import.json')); assert (await ws(type="family_kitchen/import",file=K,replace=True))["ok"]; assert (await ws(type="family_kitchen/import",file=json.load(open('/home/claude/family-kitchen-steps.json')),replace=True))["ok"]
        ID={r['name']:r['id'] for r in K['recipes']}
        # edits somebody made here: one to servings, one to the shopping lines of a recipe Notion also changed, one tier
        P=json.load(open('patch.json')); chg=[r for r in P['recipes'] if r['was'] and any('choice' in l for l in r['now']['lines'])]; vic=chg[0]
        print("EDIT",await ws(type="family_kitchen/edit_recipe",recipe=ID["Pancakes"],changes={"servings":4,"tier":"To try"})); l=(await ws(type="family_kitchen/recipe",recipe=vic['id']))["r"]["lines"][0]; await ws(type="family_kitchen/edit_line",recipe=vic['id'],line=0,ingredient=l["ingredient"],qty=(l["qty"] or 1)*3)
        before=(await ws(type="family_kitchen/export"))["r"]
        await g.add_script_tag(path='merge.js'); await g.evaluate("p=>{window.fkP=p}",P)
        r=await g.evaluate("async()=>{const h=document.querySelector('home-assistant').hass; const live=await h.callWS({type:'family_kitchen/export'}); const m=fkMerge(live,fkP); const res=await h.callWS({type:'family_kitchen/import',file:m.file,replace:true}); return {log:m.log,res}}")
        L=r["log"]; print(r["res"],len(L["added"]),"added",len(L["updated"]),"updated",L["items"],"new items",L["ideas"],"ideas"); check("counts",len(L["added"])==47 and L["ideas"]==21 and r["res"]["recipes"]==142)
        check("what was edited here stays",sorted(L["kept"])==sorted(["Pancakes.tier",vic['now']['name']+".lines"]),L["kept"])
        A=(await ws(type="family_kitchen/export"))["r"]; R={x['id']:x for x in A['recipes']}; check("Pancakes still 4 and To try",R[ID["Pancakes"]]["servings"]==4 and R[ID["Pancakes"]]["tier"]=="To try")
        again=await g.evaluate("async()=>{const h=document.querySelector('home-assistant').hass; const live=await h.callWS({type:'family_kitchen/export'}); const m=fkMerge(live,fkP); return [m.log.added.length,m.log.items,m.log.ideas]}"); check("running it twice adds nothing",again==[0,0,0],again)
        bad=[]
        for p_ in P['recipes']:
            x=R[p_['id']]
            for k,v in p_['now'].items():
                y=x.get(k)
                if k=='lines': v,y=[sorted(json.dumps([l['ingredient'],l['qty'],l['as_written'],l.get('choice'),bool(l.get('usual')) if l.get('choice') else None]) for l in q) for q in(v,y)]
                if k=='meal_types': v,y=sorted(v),sorted(y)
                if (v or None)!=(y or None): bad.append((x['name'],k))
        check("every recipe matches Notion except those edits",sorted(set(bad))==sorted({("Pancakes","tier"),("Pancakes","servings"),(vic['now']['name'],"lines")}),bad)
        check("meals from before untouched",[m for m in A['meals'] if m['week']!='2026-12-28']==before['meals'] and A['shopping_week']==before['shopping_week'])
        o=(await ws(type="family_kitchen/export"))["r"]; D={'recipes':{x['id']:x for x in o['recipes']},'ingredients':{x['id']:x for x in o['ingredients']},'meals':{},'approvals':{},'shopping_week':'2026-12-28','extra':{'recipes':[],'house':{},'past':[]}}
        pr=[]
        for x in o['recipes']:
            D['meals']={'m':{'id':'m','week':'2026-12-28','day':'Mon','slot':'Confirmed','type':'Cook','title':x['name'],'recipe':x['id'],'servings':None,'picks':[]}}; s=rules.shopping_list(D,'2026-12-28'); new=x['name'] in L['added']
            if s['problems'] and new: pr.append((x['name'],[q['text'] for q in s['problems']]))
        check("every new recipe can be shopped for",not pr,pr)
        w=rules.amount_warnings(D); print("AMOUNTS",[(D['recipes'][i]['name'],[q['text'] for q in v]) for i,v in w.items()]); print("MISSING",[(x['name'],m) for x in o['recipes'] if (m:=rules.missing_lines(D,x))])
        json.dump(o,open('/tmp/merged.json','w'),ensure_ascii=False)
        # ideas on the page
        await ws(type="family_kitchen/start_week",week="2026-12-28"); await shots.go(g,"dinners","family-kitchen-dinners-card"); await g.wait_for_timeout(800); await g.screenshot(path="y_week.png")
        await b.close(); print("MERGE ALL PASS" if ok else "MERGE FAILED")
asyncio.run(main())
