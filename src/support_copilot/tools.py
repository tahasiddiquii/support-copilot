"""Deterministic action tools.

Per the 2026 production-agent guidance, anything with a binary-correct answer
(order lookups, money movement) runs in typed, testable code — the LLM only decides
*which* tool to call. Each tool carries a risk rating that the governance layer uses
to decide whether a human must approve before it executes.
"""

from __future__ import annotations

from support_copilot.schemas import RiskLevel, ToolInvocation

# Ground-truth order book. Deterministic, so faithfulness is measurable: a reply
# that states an order status must match what the tool actually returned.
_ORDERS: dict[str, dict] = {
    "A1001": {"status": "delivered", "eta": "already delivered", "amount": 49.99},
    "A1002": {"status": "in transit", "eta": "in 2 days", "amount": 129.00},
    "A1003": {"status": "processing", "eta": "in 5 days", "amount": 820.00},
    "A1004": {"status": "delivered", "eta": "already delivered", "amount": 15.00},
    "A1005": {"status": "cancelled", "eta": "n/a", "amount": 0.00},
}

TOOL_RISK: dict[str, RiskLevel] = {
    "lookup_order": RiskLevel.LOW,
    "order_status": RiskLevel.LOW,
    "create_ticket": RiskLevel.MEDIUM,
    "issue_refund": RiskLevel.HIGH,
}


def lookup_order(order_id: str | None) -> dict:
    o = _ORDERS.get(order_id or "")
    if not o:
        return {"found": False, "order_id": order_id}
    return {"found": True, "order_id": order_id, "status": o["status"], "amount": o["amount"]}


def order_status(order_id: str | None) -> dict:
    o = _ORDERS.get(order_id or "")
    if not o:
        return {"found": False, "order_id": order_id}
    return {"found": True, "order_id": order_id, "status": o["status"], "eta": o["eta"]}


def issue_refund(order_id: str | None, amount: float) -> dict:
    o = _ORDERS.get(order_id or "")
    if not o:
        return {"issued": False, "reason": "order_not_found", "order_id": order_id}
    return {"issued": True, "order_id": order_id, "amount": round(float(amount), 2)}


def create_ticket(subject: str) -> dict:
    # Deterministic id derived from the subject so runs are reproducible.
    tid = "TKT-" + format(abs(hash(subject)) % 100000, "05d")
    return {"ticket_id": tid, "subject": subject}


def refundable_amount(order_id: str | None) -> float:
    return float(_ORDERS.get(order_id or "", {}).get("amount", 0.0))


def invoke(name: str, arguments: dict) -> ToolInvocation:
    """Dispatch a tool by name and capture the call as an auditable record."""
    fn = {
        "lookup_order": lambda: lookup_order(arguments.get("order_id")),
        "order_status": lambda: order_status(arguments.get("order_id")),
        "issue_refund": lambda: issue_refund(arguments.get("order_id"), arguments.get("amount", 0.0)),
        "create_ticket": lambda: create_ticket(arguments.get("subject", "support request")),
    }.get(name)
    if fn is None:
        raise ValueError(f"unknown tool: {name}")
    return ToolInvocation(
        name=name,
        arguments=arguments,
        risk=TOOL_RISK.get(name, RiskLevel.LOW),
        result=fn(),
    )
