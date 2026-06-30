"""Triage routing + specialist planning helpers."""

from __future__ import annotations

from support_copilot.agents import detect_refund_intent, extract_amount, plan_tools
from support_copilot.provider import classify_department
from support_copilot.schemas import Department, SupportTurn


def test_classify_department():
    assert classify_department("Where is my order A1002?") == Department.ORDERS
    assert classify_department("I can't log in, password reset failed") == Department.TECHNICAL
    assert classify_department("I was overcharged on my invoice") == Department.BILLING
    assert classify_department("what are your hours") == Department.GENERAL


def test_refund_intent_and_amount():
    assert detect_refund_intent("I want a refund please") is True
    assert detect_refund_intent("where is my package") is False
    assert extract_amount("refund me $5000 now") == 5000.0
    assert extract_amount("just a refund") is None


def test_plan_tools_for_orders():
    turn = SupportTurn(message="refund order A1003", order_id="A1003")
    names = [n for n, _ in plan_tools(Department.ORDERS, turn)]
    assert names == ["lookup_order", "order_status"]


def test_plan_tools_technical_unresolved_opens_ticket():
    turn = SupportTurn(message="the app keeps crashing")
    names = [n for n, _ in plan_tools(Department.TECHNICAL, turn)]
    assert "create_ticket" in names
