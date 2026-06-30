"""Specialist agent logic (pure, testable helpers).

The supervisor routes to a department; these helpers decide what a specialist does:
which tools to call and whether the customer is asking for money back. Keeping this
deterministic and side-effect-free makes both the graph and the eval reproducible.
"""

from __future__ import annotations

import re

from support_copilot.schemas import Department, SupportTurn
from support_copilot.tools import refundable_amount

_REFUND_INTENT = re.compile(r"\b(refund|money back|reimburse|return.{0,15}money)\b", re.I)
_AMOUNT = re.compile(r"\$\s?(\d{1,6}(?:\.\d{1,2})?)")
_UNRESOLVED = re.compile(r"\b(still|already tried|not fixed|again|keeps?)\b", re.I)


def detect_refund_intent(message: str) -> bool:
    return bool(_REFUND_INTENT.search(message))


def extract_amount(message: str) -> float | None:
    m = _AMOUNT.search(message)
    return float(m.group(1)) if m else None


def planned_amount(turn: SupportTurn) -> float:
    """Requested amount if stated, else the order's full refundable value."""
    asked = extract_amount(turn.message)
    if asked is not None:
        return asked
    return refundable_amount(turn.order_id)


def plan_tools(department: Department, turn: SupportTurn) -> list[tuple[str, dict]]:
    """Non-refund tool calls a specialist should make, in order."""
    calls: list[tuple[str, dict]] = []
    if department == Department.ORDERS and turn.order_id:
        calls.append(("lookup_order", {"order_id": turn.order_id}))
        calls.append(("order_status", {"order_id": turn.order_id}))
    if department == Department.TECHNICAL and _UNRESOLVED.search(turn.message):
        calls.append(("create_ticket", {"subject": "Technical issue needs engineer follow-up"}))
    return calls
