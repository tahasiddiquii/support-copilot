"""Deterministic offline "LLM" provider + optional cloud providers.

The mock provider makes the whole workflow reproducible with zero API keys: intent
classification is rule-based and specialist replies are templated over *real* tool
results and retrieved KB passages (so faithfulness can be measured honestly — the
reply never invents order data). Point at OpenAI/Anthropic by changing one setting.
"""

from __future__ import annotations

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
    """OpenAI/Anthropic adapter (lazy import).

    Routing stays deterministic (rule-based) — it's fast, cheap, and keeps the eval
    reproducible — but reply *generation* calls the configured model, grounded on the
    same KB passages and tool results. Any error (missing key, no network) degrades
    gracefully to the deterministic composer, so a turn never crashes.
    """

    _SYSTEM = (
        "You are a customer-support agent. Be concise, use only the provided context, "
        "and never invent order numbers, statuses, or refund amounts."
    )

    def __init__(self, kind: str, model: str) -> None:
        self.name = kind
        self._model = model
        self._mock = MockProvider()

    def classify(self, message: str) -> Department:
        return self._mock.classify(message)

    @staticmethod
    def _context(passages: list[Citation], tools: list[ToolInvocation]) -> str:
        lines = [f"- KB article: {p.title}" for p in passages]
        lines += [f"- tool {t.name} -> {t.result}" for t in tools if t.result]
        return "\n".join(lines) or "(no additional context)"

    def draft_reply(
        self,
        *,
        department: Department,
        message: str,
        passages: list[Citation],
        tools: list[ToolInvocation],
    ) -> str:
        prompt = (
            f"Customer message: {message}\n\n"
            f"Context:\n{self._context(passages, tools)}\n\n"
            "Write the support reply."
        )
        try:
            if self.name == "openai":
                from openai import OpenAI

                resp = OpenAI().chat.completions.create(
                    model=self._model,
                    temperature=0,
                    messages=[
                        {"role": "system", "content": self._SYSTEM},
                        {"role": "user", "content": prompt},
                    ],
                )
                return (resp.choices[0].message.content or "").strip()

            from anthropic import Anthropic

            resp = Anthropic().messages.create(
                model=self._model,
                max_tokens=512,
                system=self._SYSTEM,
                messages=[{"role": "user", "content": prompt}],
            )
            return resp.content[0].text.strip()
        except Exception:
            # Graceful fallback keeps the workflow running offline or on any API error.
            return self._mock.draft_reply(
                department=department, message=message, passages=passages, tools=tools
            )


def get_provider(settings: Settings):
    if settings.provider in ("openai", "anthropic"):
        return _CloudProvider(settings.provider, settings.model)
    return MockProvider()
