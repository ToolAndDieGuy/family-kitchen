import asyncio,json,shots
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"]); g=await shots.ctx(b,"alex",1920,1080,dark=True)
        await shots.go(g,"recipes","family-kitchen-recipes-card"); g.set_default_timeout(60000)
        ws=lambda **k: g.evaluate("async m=>{try{return {ok:1,r:await document.querySelector('home-assistant').hass.callWS(m)}}catch(e){return {ok:0,e:e.message||e.code}}}",k)
        assert (await ws(type="family_kitchen/import",file=json.load(open('kitchen_import.json')),replace=True))["ok"]; assert (await ws(type="family_kitchen/import",file=json.load(open('/home/claude/family-kitchen-steps.json')),replace=True))["ok"]
        rows=[r for r in json.load(open('photo_rows.json')) if r[3]][:2]; new=[r for r in json.load(open('photo_rows.json')) if not r[3]][:6]
        UP="""async()=>{const f=(r,o=[])=>{if(r.querySelectorAll)for(const e of r.querySelectorAll('*')){if(e.localName==='family-kitchen-recipes-card')o.push(e);if(e.shadowRoot)f(e.shadowRoot,o)}return o};
          const c=f(document)[0]; let i=document.getElementById('fkup'); const out=[]; for(const x of i.files){try{await c.addPhoto(x.name.replace('.jpg',''),x);out.push(1)}catch(e){out.push(String(e.message||e))}} return out}"""
        await g.evaluate("()=>{const i=document.createElement('input');i.type='file';i.multiple=true;i.id='fkup';document.body.append(i)}")
        await g.set_input_files('#fkup',[f'newphotos/{r[0]}.jpg' for r in rows]); print(await g.evaluate(UP))
        A=(await ws(type="family_kitchen/export"))["r"]
        await g.add_script_tag(path='merge.js'); await g.evaluate("p=>{window.fkP=p}",json.load(open('patch.json')))
        r=await g.evaluate("async()=>{const h=document.querySelector('home-assistant').hass; const live=await h.callWS({type:'family_kitchen/export'}); const m=fkMerge(live,fkP); return h.callWS({type:'family_kitchen/import',file:m.file,replace:true})}"); print(r)
        B=(await ws(type="family_kitchen/export"))["r"]; RB={x['id']:x for x in B['recipes']}
        ph=[x for x in A['recipes'] if x.get('photo')]; print('photos before',len(ph),'kept',sum(RB[x['id']].get('photo')==x['photo'] for x in ph))
        print('photo opens',await g.evaluate("async id=>(await document.querySelector('home-assistant').hass.fetchWithAuth('/api/image/serve/'+id+'/original')).status",ph[0]['photo']))
        for k in A:
            if k not in('recipes','ingredients','meals'): print(k,'same' if A[k]==B[k] else ('DIFFERENT',str(A[k])[:200],str(B[k])[:200]))
        IB={x['id']:x for x in B['ingredients']}; print('pantry answers same',all(IB[i['id']][k]==i[k] for i in A['ingredients'] for k in('have_it','on_hand')))
        await g.set_input_files('#fkup',[f'newphotos/{r[0]}.jpg' for r in new]); print('new photos',await g.evaluate(UP))
        B=(await ws(type="family_kitchen/export"))["r"]; print('photos now',sum(bool(x.get('photo')) for x in B['recipes']))
        await b.close()
asyncio.run(main())
