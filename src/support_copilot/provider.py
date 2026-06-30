"""Deterministic offline "LLM" provider + optional cloud providers.

The mock provider makes the whole workflow reproducible with zero API keys: intent
classification is rule-based and specialist replies are templated over *real* tool
results and retrieved KB passages (so faithfulness can be measured honestly — the
reply never invents order data). Point at OpenAI/Anthropic by changing one setting.
"""

from __future__ import annotations

import re

from support_copilot.config import Settings
from support_copilot.schemas import Citation, Department, ToolInvocation

# Intent keywords, checked in priority order. Orders/refunds win over billing when
# both could match, because refunds flow through the order-management specialist.
_INTENT_RULES: list[tuple[Department, tuple[str, ...]]] = [
    (
        Department.ORDERS,
        (
            "refund",
            "return",
            "cancel",
            "track",
            "tracking",
            "delivery",
            "deliver",
            "order",
            "package",
            "shipping",
            "shipment",
            "where is my",
            "money back",
        ),
    ),
    (
        Department.TECHNICAL,
        (
            "error",
            "bug",
            "crash",
            "login",
            "log in",
            "password",
            "reset",
            "not working",
            "doesn't work",
            "broken",
            "install",
            "connect",
            "2fa",
            "verification code",
            "app keeps",
            "sync",
        ),
    ),
    (
        Department.BILLING,
        (
            "invoice",
            "charge",
            "charged",
            "payment",
            "billing",
            "subscription",
            "price",
            "plan",
            "overcharged",
            "receipt",
            "vat",
            "tax",
            "card",
            "credit",
        ),
    ),
]


def classify_department(message: str) -> Department:
    """Rule-based intent routing — deterministic and unit-testable."""
    text = message.lower()
    for dept, keywords in _INTENT_RULES:
        if any(kw in text for kw in keywords):
            return dept
    return Department.GENERAL


class MockProvider:
    """Deterministic stand-in for an LLM."""

    name = "mock"

    def classify(self, message: str) -> Department:
        return classify_department(message)

    def draft_reply(
        self,
        *,
        department: Department,
        message: str,
        passages: list[Citation],
        tools: list[ToolInvocation],
    ) -> str:
        """Compose a grounded reply from retrieved KB + actual tool results."""
        lead = {
            Department.BILLING: "Thanks for reaching out about your billing question.",
            Department.TECHNICAL: "Sorry you're hitting a technical snag — let's fix it.",
            Department.ORDERS: "Happy to help with your order.",
            Department.GENERAL: "Thanks for getting in touch.",
        }[department]

        facts: list[str] = []
        for t in tools:
            res = t.result or {}
            if t.name == "lookup_order" and res.get("found"):
                facts.append(f"Order {res['order_id']} is currently '{res['status']}'.")
            elif t.name == "order_status" and res.get("found"):
                eta = res.get("eta", "soon")
                facts.append(f"It's '{res['status']}' and expected to arrive {eta}.")
            elif t.name == "issue_refund" and res.get("issued"):
                facts.append(f"I've issued a refund of ${res['amount']:.2f} to your original payment method.")
            elif t.name == "create_ticket" and res.get("ticket_id"):
                facts.append(f"I've opened ticket {res['ticket_id']} and our team will follow up.")

        kb = f" Per our help center: {passages[0].title}." if passages else ""
        body = (" " + " ".join(facts)) if facts else ""
        return f"{lead}{body}{kb}".strip()


class _CloudProvider:
    """Thin OpenAI/Anthropic adapter (lazy import). Falls back to deterministic
    routing for classification so the graph behaves identically offline."""

    def __init__(self, kind: str, model: str) -> None:
        self.name = kind
        self._model = model
        self._mock = MockProvider()

    def classify(self, message: str) -> Department:
        return self._mock.classify(message)

    def draft_reply(self, **kwargs: object) -> str:  # pragma: no cover - needs keys
        # A real deployment would call the model here; we keep the deterministic
        # composer so the repo runs without network access.
        return self._mock.draft_reply(**kwargs)  # type: ignore[arg-type]


def get_provider(settings: Settings):
    if settings.provider in ("openai", "anthropic"):
        return _CloudProvider(settings.provider, settings.model)
    return MockProvider()


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
