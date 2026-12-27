"""End-to-end check against a fresh, running Home Assistant (not onboarded yet).

Usage: python tests/live_test.py http://localhost:8123
Never point this at a real house: it creates users.
"""

import asyncio, json, sys, secrets
import aiohttp

URL = sys.argv[1].rstrip("/")
CID = URL + "/"
ok = True


def check(name, cond, extra=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name, extra)


async def main():
    async with aiohttp.ClientSession() as s:

        async def token(code):
            r = await s.post(URL + "/auth/token", data={"client_id": CID, "grant_type": "authorization_code", "code": code})
            return (await r.json())["access_token"]

        async def login(user, pw):
            r = await s.post(URL + "/auth/login_flow", json={"client_id": CID, "handler": ["homeassistant", None], "redirect_uri": CID})
            f = await r.json()
            r = await s.post(URL + "/auth/login_flow/" + f["flow_id"], json={"client_id": CID, "username": user, "password": pw})
            return await token((await r.json())["result"])

        pw = secrets.token_hex(12)
        r = await s.post(
            URL + "/api/onboarding/users", json={"client_id": CID, "name": "Owner", "username": "owner", "password": pw, "language": "en"}
        )
        owner = await token((await r.json())["auth_code"])
        H = {"Authorization": f"Bearer {owner}"}

        async def flow(domain):
            r = await s.post(URL + "/api/config/config_entries/flow", headers=H, json={"handler": domain, "show_advanced_options": False})
            f = await r.json()
            for _ in range(3):
                if f.get("type") != "form":
                    break
                r = await s.post(URL + "/api/config/config_entries/flow/" + f["flow_id"], headers=H, json={})
                f = await r.json()
            return f

        f = await flow("mcp_server")
        check("MCP server added", f.get("type") == "create_entry", f.get("type"))
        f = await flow("family_kitchen")
        check("Family Kitchen added", f.get("type") == "create_entry", f.get("type"))
        entry_id = f["result"]["entry_id"]
        f2 = await flow("family_kitchen")
        check("second copy refused", f2.get("reason") == "single_instance_allowed", f2.get("reason"))

        ws = await s.ws_connect(URL + "/api/websocket")
        await ws.receive_json()
        await ws.send_json({"type": "auth", "access_token": owner})
        await ws.receive_json()
        n = 0

        async def cmd(**kw):
            nonlocal n
            n += 1
            await ws.send_json({"id": n, **kw})
            m = await ws.receive_json()
            assert m["success"], m
            return m["result"]

        async def user(name, group):
            p = secrets.token_hex(12)
            u = (await cmd(type="config/auth/create", name=name, group_ids=[group]))["user"]
            await cmd(type="config/auth_provider/homeassistant/create", user_id=u["id"], username=name.lower(), password=p)
            return u["id"], await login(name.lower(), p)

        claude_id, claude = await user("Claude", "system-admin")
        _, plain = await user("Plain", "system-users")

        async def rpc(path, tok, method, params=None):
            h = {"Accept": "application/json, text/event-stream"}
            if tok:
                h["Authorization"] = f"Bearer {tok}"
            r = await s.post(URL + path, headers=h, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
            try:
                return r.status, await r.json(content_type=None)
            except Exception:
                return r.status, None

        P = "/api/mcp/family_kitchen"
        init = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}
        st, b = await rpc(P, claude, "initialize", init)
        check("initialize", st == 200 and "result" in b, st)
        st, b = await rpc(P, claude, "tools/list")
        tools = b["result"]["tools"]
        names = [t["name"] for t in tools]
        reads = ["check_connection", "get_plan", "find_recipes", "get_recipe", "find_ingredients", "get_shopping_list"]
        check("only the reading tools are offered until changes are allowed", names == reads, names)
        print("     ", json.dumps(tools[0]))
        check("marked read-only", all(t["annotations"]["readOnlyHint"] and not t["annotations"]["destructiveHint"] for t in tools))
        st, b = await rpc(P, claude, "tools/call", {"name": "check_connection", "arguments": {}})
        res = json.loads(b["result"]["content"][0]["text"])
        print("     ", res)

        async def state(suffix):
            r = await s.get(URL + "/api/states", headers=H)
            return [x for x in await r.json() if x["entity_id"].startswith("sensor.family_kitchen") and x["entity_id"].endswith(suffix)][0]

        code = await state("connection_code")
        check("code matches the one shown in HA", res["connection_code"] == code["state"] and len(code["state"]) == 6, code["entity_id"])
        lr = await state("ai_app")
        check(
            "last-read sensor updated",
            lr["state"] not in ("unknown", "unavailable")
            and lr["attributes"]["signed_in_as"] == "Claude"
            and lr["attributes"]["reads"] == 1,
            lr["state"],
        )

        st, b = await rpc(P, claude, "tools/call", {"name": "homeassistant__call_action", "arguments": {}})
        check("other HA tools can't be called here", b["result"].get("isError") is True, b["result"]["content"][0]["text"])
        st, _ = await rpc("/api/mcp/homeassistant", claude, "tools/list")
        print("      note: same login at the full Home Assistant address ->", st)
        st, _ = await rpc(P, plain, "tools/list")
        check("non-admin refused", st == 403, st)
        st, _ = await rpc(P, None, "tools/list")
        check("no login refused", st == 401, st)

        r = await s.post(f"{URL}/api/config/config_entries/entry/{entry_id}/reload", headers=H)
        await r.json()
        await asyncio.sleep(1)
        st, b = await rpc(P, claude, "tools/call", {"name": "check_connection", "arguments": {}})
        check("works after a reload, same code", json.loads(b["result"]["content"][0]["text"])["connection_code"] == code["state"])

        await cmd(type="config/auth/delete", user_id=claude_id)
        st, _ = await rpc(P, claude, "tools/list")
        check("deleting the Claude user cuts access at once", st == 401, st)

        r = await s.delete(f"{URL}/api/config/config_entries/entry/{entry_id}", headers=H)
        await asyncio.sleep(1)
        st, _ = await rpc(P, owner, "tools/list")
        check("removing the integration removes the address", st == 404, st)
    print("ALL PASS" if ok else "FAILURES")
    sys.exit(not ok)


asyncio.run(main())
