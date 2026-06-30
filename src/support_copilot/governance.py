"""Runtime governance — the deterministic policy layer beneath the model.

High-risk actions can't fire just because the model wants them to: refunds above a
threshold require explicit human approval (a LangGraph interrupt), and refunds above
a hard cap are structurally impossible. This mirrors the "governance as infrastructure
/ kill switch" pattern from the 2026 production-agent playbooks.
"""

from __future__ import annotations

from enum import Enum

from support_copilot.config import Settings
from support_copilot.schemas import RiskLevel
from support_copilot.tools import TOOL_RISK


class RefundDisposition(str, Enum):
    AUTO = "auto"  # within policy — execute immediately
    APPROVE = "approve"  # needs a human in the loop
    DENY = "deny"  # exceeds the hard cap — refuse


def tool_risk(name: str) -> RiskLevel:
    return TOOL_RISK.get(name, RiskLevel.LOW)


def refund_disposition(amount: float, settings: Settings) -> tuple[RefundDisposition, str]:
    if amount <= 0:
        return RefundDisposition.DENY, "non-positive refund amount"
    if amount > settings.refund_hard_cap:
        return (
            RefundDisposition.DENY,
            f"${amount:.2f} exceeds the ${settings.refund_hard_cap:.0f} hard cap",
        )
    if amount <= settings.refund_auto_approve_under:
        return RefundDisposition.AUTO, f"${amount:.2f} within auto-approve policy"
    return (
        RefundDisposition.APPROVE,
        f"${amount:.2f} above the ${settings.refund_auto_approve_under:.0f} threshold — human approval required",
    )
