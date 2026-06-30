"""Typed domain model for the support workflow."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Department(str, Enum):
    """Specialist sub-agents the supervisor can hand off to."""

    BILLING = "billing"
    TECHNICAL = "technical"
    ORDERS = "orders"
    GENERAL = "general"


class RiskLevel(str, Enum):
    """Tool risk rating — drives whether a human must approve."""

    LOW = "low"  # read-only / reversible
    MEDIUM = "medium"  # writes, low blast radius
    HIGH = "high"  # irreversible or financial impact


class Action(str, Enum):
    """Terminal disposition of a turn."""

    ANSWERED = "answered"
    REFUND_ISSUED = "refund_issued"
    AWAITING_APPROVAL = "awaiting_approval"
    REFUND_DENIED = "refund_denied"
    ESCALATED = "escalated"
    BLOCKED = "blocked"


class ToolInvocation(BaseModel):
    name: str
    arguments: dict = Field(default_factory=dict)
    risk: RiskLevel = RiskLevel.LOW
    result: dict | None = None


class Citation(BaseModel):
    doc_id: str
    title: str


class Resolution(BaseModel):
    """What the customer ultimately receives, plus the audit trail."""

    reply: str
    department: Department
    action: Action
    citations: list[Citation] = Field(default_factory=list)
    tools_used: list[ToolInvocation] = Field(default_factory=list)
    guardrail_flags: list[str] = Field(default_factory=list)
    approval_required: bool = False
    approval_prompt: str | None = None
    trace_id: str | None = None

    @property
    def escalated(self) -> bool:
        return self.action in (Action.ESCALATED, Action.AWAITING_APPROVAL)


class SupportTurn(BaseModel):
    """One inbound customer message + optional context."""

    message: str
    customer_id: str = "anon"
    order_id: str | None = None
    session_id: str | None = None
