import asyncio, json, shots
from playwright.async_api import async_playwright
U=shots.U
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"]); M=json.load(open('/tmp/merged.json')); R=next(r["id"] for r in M["recipes"] if r["name"]=="Creamy Tuscan Salmon")
        for name,w,h,mob in(("phone",390,844,True),("computer",1400,700,False),("wall",1920,1080,True)):
            q=await shots.ctx(b,"sam",w,h,dark=True,mobile=mob); c=await q.context.new_cdp_session(q)
            for tab in("dinners","groceries","recipes","ingredients","recipes/"+R):
                await q.goto(f"{U}/family_kitchen/{tab}"); await q.wait_for_selector("family-kitchen-panel #view > *",timeout=40000); await q.wait_for_timeout(1300)
                st=lambda:q.evaluate("()=>{const f=r=>{for(const e of r.querySelectorAll('*')){if(e.id=='view')return e;if(e.shadowRoot){const z=f(e.shadowRoot);if(z)return z}}};const v=f(document),h=v.getRootNode().host.getBoundingClientRect();return [v.scrollTop,v.scrollHeight-v.clientHeight,document.scrollingElement.scrollHeight-innerHeight,Math.round(h.top),Math.round(h.height)-innerHeight]}")
                s0=await st(); x,y=w/2,h*.7
                if mob:
                    await c.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":x,"y":y}]})
                    for i in range(1,9): await c.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[{"x":x,"y":y-35*i}]}); await q.wait_for_timeout(20)
                    await c.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
                else: await q.mouse.move(x,y); await q.mouse.wheel(0,300)
                await q.wait_for_timeout(600); s1=await st(); good=(s1[0]>50 or s0[1]<=0) and s0[2]<=0 and s0[3]==0 and s0[4]==0; print("PASS" if good else "FAIL",name,tab[:8],"scrolls" if s0[1]>0 else "fits",s0,s1)
        await b.close()
asyncio.run(main())
