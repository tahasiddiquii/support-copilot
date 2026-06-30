"""MCP connector — expose the support copilot as a Model Context Protocol tool.

Schema + dispatch only (dependency-free) so it runs and tests offline, ready to
register with the official ``mcp`` server SDK. Mirrors the connector pattern in the
hybrid-graph-rag repo.
"""

from __future__ import annotations

from typing import Any

from support_copilot.graph import SupportCopilot
from support_copilot.schemas import SupportTurn

_TOOLS: list[dict[str, Any]] = [
    {
        "name": "handle_support_message",
        "description": "Triage and resolve a customer support message. Returns the reply, "
        "the department it was routed to, the action taken, and any guardrail flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "The customer's message."},
                "order_id": {"type": "string", "description": "Optional order id for context."},
                "auto_approve": {
                    "type": "boolean",
                    "description": "If true, approve any pending refund inline (demo convenience).",
                    "default": False,
                },
            },
            "required": ["message"],
        },
    }
]


class SupportConnector:
    def __init__(self, copilot: SupportCopilot | None = None) -> None:
        self.copilot = copilot or SupportCopilot()

    def list_tools(self) -> list[dict[str, Any]]:
        return _TOOLS

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name != "handle_support_message":
            raise ValueError(f"unknown tool: {name}")
        approver = (lambda _p: True) if arguments.get("auto_approve") else None
        turn = SupportTurn(message=arguments["message"], order_id=arguments.get("order_id"))
        res = self.copilot.handle(turn, approver=approver)
        return {
            "reply": res.reply,
            "department": res.department.value,
            "action": res.action.value,
            "approval_required": res.approval_required,
            "guardrail_flags": res.guardrail_flags,
            "citations": [c.doc_id for c in res.citations],
        }
