"""A throwaway Home Assistant to test against: sign-ins, the websocket, and an AI app's connection.

Never point this at a real house. It creates users and loads a made-up kitchen.
"""

from __future__ import annotations

import asyncio
from datetime import date
import json
import os
from pathlib import Path
import secrets
import sys
from typing import Any

import aiohttp
import made_up

URL = os.environ.get("FAMILY_KITCHEN_TEST_URL", "http://localhost:8123")
CLIENT = URL + "/"
SAVED = Path(os.environ.get("FAMILY_KITCHEN_TEST_DIR", "/tmp/family_kitchen_test")) / "house.json"
K = "family_kitchen/"


class Report:
    """Counts what passed."""

    def __init__(self) -> None:
        """Start at nothing."""
        self.passed, self.failed = 0, 0

    def __call__(self, name: str, good: Any, about: Any = "") -> None:
        """Note one check."""
        self.passed += bool(good)
        self.failed += not good
        print(("PASS " if good else "FAIL ") + name, "" if good else about)

    def done(self) -> None:
        """Say how it went, and fail the run if something did."""
        print(f"{self.passed} passed, {self.failed} failed")
        sys.exit(self.failed > 0)


class Socket:
    """A signed-in websocket."""

    def __init__(self, socket: aiohttp.ClientWebSocketResponse) -> None:
        """Initialize."""
        self._socket, self._id, self.events = socket, 0, []  # type: ignore[var-annotated]

    async def __call__(self, kind: str, **data: Any) -> dict[str, Any]:
        """Send one command and return its answer."""
        self._id += 1
        await self._socket.send_json({"id": self._id, "type": kind, **data})
        while True:
            message = await self._socket.receive_json(timeout=30)
            if message["type"] == "event":
                self.events.append(message["event"])
            elif message["id"] == self._id:
                return message


class House:
    """The throwaway Home Assistant."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Initialize."""
        self.session = session
        self.saved: dict[str, Any] = json.loads(SAVED.read_text()) if SAVED.exists() else {}

    async def _token(self, **data: str) -> dict[str, Any]:
        async with self.session.post(URL + "/auth/token", data={"client_id": CLIENT, **data}) as answer:
            return await answer.json()

    async def sign_in(self, user: str, password: str) -> dict[str, Any]:
        """Sign in with a name and password."""
        async with self.session.post(URL + "/auth/login_flow", json={"client_id": CLIENT, "handler": ["homeassistant", None], "redirect_uri": CLIENT}) as answer:
            flow = (await answer.json())["flow_id"]
        async with self.session.post(f"{URL}/auth/login_flow/{flow}", json={"client_id": CLIENT, "username": user, "password": password}) as answer:
            return await self._token(grant_type="authorization_code", code=(await answer.json())["result"])

    async def access(self, user: str) -> str:
        """A fresh access token for a user that was made here."""
        return (await self._token(grant_type="refresh_token", refresh_token=self.saved[user]["refresh_token"]))["access_token"]

    async def socket(self, user: str) -> Socket:
        """Open a websocket as a user."""
        raw = await self.session.ws_connect(URL + "/api/websocket", max_msg_size=0)
        await raw.receive_json()
        await raw.send_json({"type": "auth", "access_token": await self.access(user)})
        assert (await raw.receive_json())["type"] == "auth_ok"
        return Socket(raw)

    async def form(self, path: str, handler: str, answers: dict[str, Any]) -> dict[str, Any]:
        """Fill in a settings form."""
        headers = {"Authorization": "Bearer " + await self.access("alex")}
        async with self.session.post(URL + path, headers=headers, json={"handler": handler}) as answer:
            flow = await answer.json()
        if flow.get("type") == "form":
            async with self.session.post(f"{URL}{path}/{flow['flow_id']}", headers=headers, json=answers) as answer:
                flow = await answer.json()
        return flow

    async def states(self) -> dict[str, dict[str, Any]]:
        """Every entity of the kitchen, by the last part of its ID."""
        async with self.session.get(URL + "/api/states", headers={"Authorization": "Bearer " + await self.access("alex")}) as answer:
            return {row["entity_id"]: row for row in await answer.json() if "family_kitchen" in row["entity_id"]}

    async def action(self, name: str, **data: Any) -> tuple[int, str]:
        """Run one of the kitchen's actions."""
        async with self.session.post(f"{URL}/api/services/family_kitchen/{name}", headers={"Authorization": "Bearer " + await self.access("alex")}, json=data) as answer:
            return answer.status, await answer.text()

    async def build(self) -> None:
        """Make the users, set up the integration, load the made-up kitchen and connect the AI app."""
        password = secrets.token_hex(12)
        async with self.session.post(URL + "/api/onboarding/users", json={"client_id": CLIENT, "name": "Alex", "username": "alex", "password": password, "language": "en"}) as answer:
            self.saved["alex"] = await self._token(grant_type="authorization_code", code=(await answer.json())["auth_code"])
        for step in ("core_config", "analytics", "integration"):
            headers = {"Authorization": "Bearer " + await self.access("alex")}
            await self.session.post(f"{URL}/api/onboarding/{step}", headers=headers, json={"client_id": CLIENT, "redirect_uri": CLIENT} if step == "integration" else {})
        alex = await self.socket("alex")
        self.saved["entry"] = (await self.form("/api/config/config_entries/flow", "family_kitchen", {}))["result"]["entry_id"]
        await self.form("/api/config/config_entries/flow", "mcp_server", {})
        for user, group in (("sam", "system-users"), ("claude", "system-admin")):
            made = (await alex("config/auth/create", name=user.title(), group_ids=[group]))["result"]["user"]["id"]
            await alex("config/auth_provider/homeassistant/create", user_id=made, username=user, password=password)
            self.saved[user] = await self.sign_in(user, password)
        await self.form("/api/config/config_entries/options/flow", self.saved["entry"], {"ai_changes": True})
        SAVED.parent.mkdir(parents=True, exist_ok=True)
        SAVED.write_text(json.dumps(self.saved))
        # Automations only listen once Home Assistant has finished starting.
        for _ in range(600):
            if (await alex("get_config"))["result"]["state"] == "RUNNING":
                break
            await asyncio.sleep(0.2)
        # Changing the settings starts the integration again.
        for _ in range(50):
            if (await alex(K + "export"))["success"]:
                break
            await asyncio.sleep(0.2)
        await self.fresh(alex)

    async def fresh(self, alex: Socket) -> dict[str, Any]:
        """Put the made-up kitchen back the way it began."""
        answer = await alex(K + "import", file={**made_up.kitchen(date.today()), "settings": {"brand": "Meijer", "stale_days": 30, "servings": 2.5, "dinner_time": "18:00"}}, replace=True)
        assert answer["success"], answer
        return answer["result"]

    async def tools(self) -> list[dict[str, Any]]:
        """The tools an AI app is offered."""
        return (await self._rpc("tools/list", {}))["tools"]

    async def _rpc(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        headers = {"Authorization": "Bearer " + await self.access("claude"), "Accept": "application/json, text/event-stream"}
        async with self.session.post(URL + "/api/mcp/family_kitchen", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) as answer:
            return (await answer.json(content_type=None))["result"]

    async def call(self, tool: str, **args: Any) -> dict[str, Any]:
        """Use a tool as the AI app. A refusal comes back as {"refused": why}."""
        result = await self._rpc("tools/call", {"name": tool, "arguments": args})
        text = result["content"][0]["text"]
        return {"refused": text} if result.get("isError") else json.loads(text)
