"""MCP connector surface."""

from __future__ import annotations

import pytest

from support_copilot.mcp_connector import SupportConnector


def test_list_tools():
    names = {t["name"] for t in SupportConnector().list_tools()}
    assert names == {"handle_support_message"}


def test_call_handle_support_message():
    out = SupportConnector().call_tool(
        "handle_support_message", {"message": "Where is my order A1002?", "order_id": "A1002"}
    )
    assert out["department"] == "orders"
    assert out["action"] == "answered"


def test_auto_approve_refund_via_connector():
    out = SupportConnector().call_tool(
        "handle_support_message",
        {"message": "refund my order A1003", "order_id": "A1003", "auto_approve": True},
    )
    assert out["action"] == "refund_issued"


def test_unknown_tool_raises():
    with pytest.raises(ValueError):
        SupportConnector().call_tool("nope", {})
