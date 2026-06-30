"""Deterministic tools + the governance policy layer."""

from __future__ import annotations

from support_copilot.config import Settings
from support_copilot.governance import RefundDisposition, refund_disposition, tool_risk
from support_copilot.schemas import RiskLevel
from support_copilot.tools import invoke, issue_refund, lookup_order, order_status


def test_lookup_and_status_ground_truth():
    assert lookup_order("A1002")["status"] == "in transit"
    assert order_status("A1003")["eta"] == "in 5 days"
    assert lookup_order("NOPE")["found"] is False


def test_issue_refund_records_amount():
    out = issue_refund("A1001", 49.99)
    assert out["issued"] is True
    assert out["amount"] == 49.99


def test_tool_risk_rating():
    assert tool_risk("issue_refund") == RiskLevel.HIGH
    assert tool_risk("lookup_order") == RiskLevel.LOW


def test_invoke_captures_audit_record():
    inv = invoke("lookup_order", {"order_id": "A1001"})
    assert inv.name == "lookup_order"
    assert inv.risk == RiskLevel.LOW
    assert inv.result["found"] is True


def test_refund_disposition_thresholds():
    s = Settings(refund_auto_approve_under=100.0, refund_hard_cap=2000.0)
    assert refund_disposition(50, s)[0] == RefundDisposition.AUTO
    assert refund_disposition(820, s)[0] == RefundDisposition.APPROVE
    assert refund_disposition(5000, s)[0] == RefundDisposition.DENY
    assert refund_disposition(0, s)[0] == RefundDisposition.DENY
