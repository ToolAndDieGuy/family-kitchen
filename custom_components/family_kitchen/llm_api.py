"""The kitchen tool set offered to AI apps such as Claude.

Home Assistant's own MCP server gives every registered tool set its own address,
so an app connected to /api/mcp/family_kitchen is offered these tools and no others.
"""

from __future__ import annotations

from typing import override

from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LLM_API_ID, NAME
from .data import ConnectionLog

PROMPT = (
    "Family Kitchen holds this family's recipes, weekly dinner plan and shopping list, "
    "but this version doesn't share them here yet: the only tool is check_connection. "
    "Never invent recipe, meal plan or shopping data."
)


class CheckConnectionTool(llm.Tool):
    """Return the connection code shown in Home Assistant."""

    name = "check_connection"
    title = "Check the Family Kitchen connection"
    description = (
        "Checks that Family Kitchen in Home Assistant can be reached. Returns the "
        "connection code that Home Assistant shows on the Family Kitchen device. "
        "Report the code exactly as returned. Changes nothing in the house."
    )
    integration = DOMAIN
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    def __init__(self, log: ConnectionLog) -> None:
        """Initialize the tool."""
        self._log = log

    @override
    async def async_call(
        self,
        hass: HomeAssistant,
        tool_input: llm.ToolInput,
        llm_context: llm.LLMContext,
    ) -> llm.ToolResult:
        """Return the code and note the read."""
        user = None
        if llm_context.context and llm_context.context.user_id:
            user = await hass.auth.async_get_user(llm_context.context.user_id)
        self._log.async_record_read(user.name if user else None)
        return llm.ToolResult(
            data={
                "connected": True,
                "connection_code": self._log.code,
                "home_assistant_time": dt_util.now().isoformat(timespec="seconds"),
                "signed_in_as": user.name if user else None,
            }
        )


class FamilyKitchenAPI(llm.API):
    """The Family Kitchen tool set."""

    def __init__(self, hass: HomeAssistant, log: ConnectionLog) -> None:
        """Initialize the tool set."""
        super().__init__(hass=hass, id=LLM_API_ID, name=NAME, requires_admin=True)
        self._tools: list[llm.Tool] = [CheckConnectionTool(log)]

    @override
    async def async_get_api_instance(self, llm_context: llm.LLMContext) -> llm.APIInstance:
        """Return the tools."""
        return llm.APIInstance(
            api=self,
            api_prompt=PROMPT,
            llm_context=llm_context,
            tools=list(self._tools),
        )
