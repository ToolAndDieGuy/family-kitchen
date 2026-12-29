import asyncio,json,shots
from playwright.async_api import async_playwright
import sys,types,importlib
p=types.ModuleType('fk');p.__path__=['/home/claude/family-kitchen/custom_components/family_kitchen'];sys.modules['fk']=p; rules=importlib.import_module('fk.rules')
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"]); g=await shots.ctx(b,"alex",1920,1080,dark=True)
        await shots.go(g,"recipes","family-kitchen-recipes-card"); g.set_default_timeout(60000)
        M=json.load(open('/tmp/merged.json'))
        for r in M['recipes']:
            if r['name']=='Pancakes': r['servings']=None
        await g.evaluate("async f=>document.querySelector('home-assistant').hass.callWS({type:'family_kitchen/import',file:f,replace:true})",M)
        await g.evaluate(open('fix.js').read()); print(await g.evaluate(open('add.js').read())); print('again',await g.evaluate(open('add.js').read()))
        o=await g.evaluate("async()=>document.querySelector('home-assistant').hass.callWS({type:'family_kitchen/export'})")
        D={'recipes':{x['id']:x for x in o['recipes']},'ingredients':{x['id']:x for x in o['ingredients']},'meals':{}}
        print('amounts left',[(D['recipes'][i]['name'],v) for i,v in rules.amount_warnings(D).items()]); print('missing left',[(x['name'],m) for x in o['recipes'] if (m:=rules.missing_lines(D,x))])
        for n in ('Maple Old Fashioned','Easy Instant Pot Beef Stew','Slow Cooker Venison Mississippi Pot Roast'):
            i=next(x['id'] for x in o['recipes'] if x['name']==n); D2={**D,'meals':{'m':{'id':'m','week':'2026-12-28','day':'Mon','slot':'Confirmed','type':'Cook','title':n,'recipe':i,'servings':None,'picks':[]}},'approvals':{},'shopping_week':'2026-12-28','extra':{'recipes':[],'house':{},'past':[]}}
            s=rules.shopping_list(D2,'2026-12-28'); print(n,{k:([(x.get('name'),x.get('packages') or x.get('buy')) for x in v] if isinstance(v,list) else v) for k,v in s.items() if k in('buy','house','problems','lines','staples')} or list(s))
        await b.close()
asyncio.run(main())
