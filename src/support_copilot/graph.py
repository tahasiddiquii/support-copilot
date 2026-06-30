"""The support workflow as a LangGraph state machine.

```
guard_input ─▶ triage ─▶ retrieve ─▶ act ─▶ refund_gate ─▶ compose ─▶ guard_output
     │                                          │
     └─ blocked ─▶ END                          └─ interrupt() ─▶ human approval
```

`refund_gate` is where runtime governance bites: a refund above the policy threshold
calls LangGraph's ``interrupt()``, pausing the run until a human approves or denies.
The graph is compiled with a checkpointer so the paused state survives between the
two ``invoke`` calls.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from support_copilot.agents import detect_refund_intent, plan_tools, planned_amount
from support_copilot.config import Settings, get_settings
from support_copilot.governance import RefundDisposition, refund_disposition
from support_copilot.guardrails import scan_input, scan_output
from support_copilot.provider import get_provider
from support_copilot.retrieval import KnowledgeBase
from support_copilot.schemas import (
    Action,
    Citation,
    Department,
    Resolution,
    SupportTurn,
    ToolInvocation,
)
from support_copilot.tools import invoke as invoke_tool
from support_copilot.tracing import Tracer

if TYPE_CHECKING:
    from collections.abc import Callable

_BLOCKED_REPLY = (
    "I can't help with that request as written. If you have a genuine account or order "
    "question, please rephrase and I'll be glad to help."
)


class State(TypedDict, total=False):
    message: str
    customer_id: str
    order_id: str | None
    session_id: str | None
    department: str
    guardrail_flags: list[str]
    blocked: bool
    passages: list[dict]
    tools: list[dict]
    refund_amount: float | None
    refund_disposition: str | None
    refund_reason: str | None
    approved: bool | None
    reply: str
    action: str


class SupportCopilot:
    """Compiled support graph + a thin two-phase runner for human approvals."""

    def __init__(self, settings: Settings | None = None, kb: KnowledgeBase | None = None) -> None:
        self.settings = settings or get_settings()
        self.provider = get_provider(self.settings)
        self.kb = kb or KnowledgeBase()
        self.tracer = Tracer(self.settings)
        self._app = self._build()

    # ---- graph nodes -------------------------------------------------

    def _guard_input(self, state: State) -> dict:
        res = scan_input(state["message"])
        return {"message": res.sanitized, "guardrail_flags": list(res.flags), "blocked": res.blocked}

    def _blocked(self, state: State) -> dict:
        return {"reply": _BLOCKED_REPLY, "action": Action.BLOCKED.value}

    def _triage(self, state: State) -> dict:
        return {"department": self.provider.classify(state["message"]).value}

    def _retrieve(self, state: State) -> dict:
        passages = self.kb.search(state["message"], k=self.settings.kb_top_k)
        return {"passages": [p.model_dump(mode="json") for p in passages]}

    def _act(self, state: State) -> dict:
        dept = Department(state["department"])
        turn = SupportTurn(
            message=state["message"],
            customer_id=state.get("customer_id", "anon"),
            order_id=state.get("order_id"),
        )
        tools: list[ToolInvocation] = [invoke_tool(n, a) for n, a in plan_tools(dept, turn)]
        out: dict[str, Any] = {"tools": [t.model_dump(mode="json") for t in tools]}

        if dept == Department.ORDERS and detect_refund_intent(state["message"]):
            order_ok = any(t.name == "lookup_order" and (t.result or {}).get("found") for t in tools)
            if not order_ok:
                ticket = invoke_tool("create_ticket", {"subject": "Refund request needs review"})
                out["tools"] = [*out["tools"], ticket.model_dump(mode="json")]
                out["action"] = Action.ESCALATED.value
            else:
                amount = planned_amount(turn)
                disp, reason = refund_disposition(amount, self.settings)
                out["refund_amount"] = amount
                out["refund_disposition"] = disp.value
                out["refund_reason"] = reason
        return out

    def _refund_gate(self, state: State) -> dict:
        amount = state.get("refund_amount")
        if amount is None:
            return {}
        disp = RefundDisposition(state["refund_disposition"])
        order_id = state.get("order_id")

        if disp == RefundDisposition.DENY:
            return {"action": Action.REFUND_DENIED.value}
        if disp == RefundDisposition.AUTO:
            return self._do_refund(state, order_id, amount, approved=True)

        # APPROVE: pause for a human. On resume, `decision` is the human's answer.
        decision = interrupt(
            {
                "kind": "refund_approval",
                "order_id": order_id,
                "amount": amount,
                "reason": state.get("refund_reason"),
            }
        )
        approved = decision.get("approved") if isinstance(decision, dict) else bool(decision)
        if approved:
            return self._do_refund(state, order_id, amount, approved=True)
        return {"action": Action.REFUND_DENIED.value, "approved": False}

    def _do_refund(self, state: State, order_id: str | None, amount: float, *, approved: bool) -> dict:
        inv = invoke_tool("issue_refund", {"order_id": order_id, "amount": amount})
        return {
            "tools": [*state.get("tools", []), inv.model_dump(mode="json")],
            "action": Action.REFUND_ISSUED.value,
            "approved": approved,
        }

    def _compose(self, state: State) -> dict:
        dept = Department(state["department"])
        passages = [Citation(**c) for c in state.get("passages", [])]
        tools = [ToolInvocation(**t) for t in state.get("tools", [])]
        reply = self.provider.draft_reply(
            department=dept, message=state["message"], passages=passages, tools=tools
        )
        action = state.get("action") or Action.ANSWERED.value
        if action == Action.REFUND_DENIED.value:
            reply = f"{reply} I wasn't able to process that refund automatically: {state.get('refund_reason', 'it needs review')}. I've flagged it for our team."
        elif action == Action.ESCALATED.value:
            reply = f"{reply} I've escalated this to a specialist who will follow up shortly."
        return {"reply": reply, "action": action}

    def _guard_output(self, state: State) -> dict:
        res = scan_output(state["reply"])
        flags = list(state.get("guardrail_flags", [])) + [f"out:{f}" for f in res.flags]
        return {"reply": res.sanitized, "guardrail_flags": flags}

    # ---- graph wiring ------------------------------------------------

    def _build(self):
        g: StateGraph = StateGraph(State)
        g.add_node("guard_input", self._guard_input)
        g.add_node("blocked", self._blocked)
        g.add_node("triage", self._triage)
        g.add_node("retrieve", self._retrieve)
        g.add_node("act", self._act)
        g.add_node("refund_gate", self._refund_gate)
        g.add_node("compose", self._compose)
        g.add_node("guard_output", self._guard_output)

        g.add_edge(START, "guard_input")
        g.add_conditional_edges(
            "guard_input",
            lambda s: "blocked" if s.get("blocked") else "triage",
            {"blocked": "blocked", "triage": "triage"},
        )
        g.add_edge("blocked", END)
        g.add_edge("triage", "retrieve")
        g.add_edge("retrieve", "act")
        g.add_edge("act", "refund_gate")
        g.add_edge("refund_gate", "compose")
        g.add_edge("compose", "guard_output")
        g.add_edge("guard_output", END)
        return g.compile(checkpointer=MemorySaver())

    # ---- public API --------------------------------------------------

    def _resolution(self, state: dict) -> Resolution:
        return Resolution(
            reply=state.get("reply", ""),
            department=Department(state.get("department", "general")),
            action=Action(state.get("action", Action.ANSWERED.value)),
            citations=[Citation(**c) for c in state.get("passages", [])],
            tools_used=[ToolInvocation(**t) for t in state.get("tools", [])],
            guardrail_flags=state.get("guardrail_flags", []),
        )

    def handle(self, turn: SupportTurn, approver: Callable[[dict], bool] | None = None) -> Resolution:
        """Run a turn end-to-end. If a refund needs approval and `approver` is given,
        it is consulted inline; otherwise an AWAITING_APPROVAL resolution is returned
        and the caller resumes later via :meth:`resume`."""
        thread = turn.session_id or uuid.uuid4().hex
        config = {"configurable": {"thread_id": thread}}
        init: State = {
            "message": turn.message,
            "customer_id": turn.customer_id,
            "order_id": turn.order_id,
            "session_id": thread,
        }
        with self.tracer.trace("support_turn", input=turn.message, session_id=thread) as tr:
            result = self._app.invoke(init, config=config)
            while "__interrupt__" in result and approver is not None:
                payload = result["__interrupt__"][0].value
                result = self._app.invoke(Command(resume=bool(approver(payload))), config=config)

            if "__interrupt__" in result:
                payload = result["__interrupt__"][0].value
                res = self._resolution(result)
                res.action = Action.AWAITING_APPROVAL
                res.approval_required = True
                res.approval_prompt = (
                    f"Approve refund of ${payload['amount']:.2f} on order {payload['order_id']}? "
                    f"({payload.get('reason', '')})"
                )
                res.reply = (
                    "Your refund needs a quick human review and has been sent for approval. "
                    "You'll hear back shortly."
                )
            else:
                res = self._resolution(result)
            res.trace_id = tr.id
            tr.score("resolved", 1.0 if res.action in (Action.ANSWERED, Action.REFUND_ISSUED) else 0.0)
            return res

    def resume(self, session_id: str, approved: bool) -> Resolution:
        """Resume a turn that paused for human approval."""
        config = {"configurable": {"thread_id": session_id}}
        result = self._app.invoke(Command(resume=approved), config=config)
        return self._resolution(result)
