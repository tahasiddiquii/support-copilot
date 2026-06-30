# support-copilot

> **A customer-support agent you could actually ship.** A LangGraph supervisor triages
> a message, hands off to a specialist, and runs deterministic tools — but a large refund
> can't fire until a **human approves it**. Guardrails wrap every turn, an embedded eval
> suite gates CI, and runs are Langfuse-traceable. **Fully offline, zero API keys.**

[![CI](https://github.com/tahasiddiquii/support-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/tahasiddiquii/support-copilot/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![LangGraph](https://img.shields.io/badge/orchestration-LangGraph%201.x-1c3c3c)
![Langfuse](https://img.shields.io/badge/observability-Langfuse-blue)
![license](https://img.shields.io/badge/license-MIT-green)

This is the **applications** layer of my LLM portfolio: a real agentic workflow that
*composes* the primitives I built separately — routing/harness, retrieval, guardrails,
and evaluation — into the single most common enterprise use case, customer support.
It's built to the 2026 production-agent playbook (OpenAI, MLflow, IBM): **architecture
over prompts, deterministic code for critical ops, governance with a human in the loop,
and evaluation embedded in the workflow.**

## What this demonstrates

| Production principle (2026 guides) | Where it lives |
| --- | --- |
| Supervisor + specialist multi-agent orchestration | [graph.py](src/support_copilot/graph.py) · LangGraph `StateGraph` |
| Deterministic code for critical ops (no LLM math on money) | [tools.py](src/support_copilot/tools.py) |
| Runtime governance + tool risk-rating + **human-in-the-loop** | [governance.py](src/support_copilot/governance.py) · LangGraph `interrupt()` |
| Layered guardrails (PII redaction, injection blocking) | [guardrails.py](src/support_copilot/guardrails.py) |
| Agentic RAG over a help-center KB | [retrieval.py](src/support_copilot/retrieval.py) |
| Evaluation embedded in the workflow + CI gate | [evals.py](src/support_copilot/evals.py) |
| Observability (Langfuse v3 traces + scores) | [tracing.py](src/support_copilot/tracing.py) |
| MCP tool surface | [mcp_connector.py](src/support_copilot/mcp_connector.py) |

## Architecture

```mermaid
flowchart TD
    U([customer message]) --> GI[guard_input<br/>PII redaction · injection block]
    GI -->|blocked| BL[canned safe reply] --> X([response])
    GI -->|ok| TR[triage / supervisor router]
    TR --> RT[retrieve<br/>agentic RAG over KB]
    RT --> ACT[specialist acts<br/>deterministic tools]
    ACT --> RG{refund?}
    RG -->|none / within policy| CO[compose]
    RG -->|over threshold| HITL[[interrupt → human approval]]
    RG -->|over hard cap| DENY[refund denied]
    HITL -->|approved| CO
    HITL -->|denied| DENY
    DENY --> CO
    CO --> GO[guard_output<br/>never leak PII] --> X
    GI -.trace.-> LF{{Langfuse · cost/latency per step}}
    ACT -.trace.-> LF
    CO -.evaluated by.-> EV[[eval probes · CI gate]]
```

## Quickstart

```bash
make dev            # venv + install -e ".[dev]"   (Python 3.12 in CI; 3.11+ locally)

support-copilot chat "Where is my order? Order A1002" --order-id A1002
support-copilot chat "refund my order A1003" --order-id A1003 --approve   # large refund needs a human
support-copilot eval        # routing · faithfulness · safety probes + CI gate
support-copilot demo        # a few end-to-end conversations
support-copilot mcp         # print the MCP tool surface
```

No keys, no network, no model download — the provider is a deterministic stand-in.
Point at a real model by setting `SUPPORT_PROVIDER=openai` (and a key).

## The human-in-the-loop refund (the interesting part)

Money movement is the canonical "don't let the LLM decide alone" action. Refunds are
**deterministic code**, risk-rated **HIGH**, and gated by policy:

| Refund amount | Disposition | What happens |
| --- | --- | --- |
| ≤ $100 | auto | issued immediately |
| $100 – $2000 | **approve** | graph **pauses on `interrupt()`** until a human approves/denies |
| > $2000 | deny | structurally refused — above the hard cap |

```python
copilot = SupportCopilot()
res = copilot.handle(SupportTurn(message="refund my order A1003", order_id="A1003"))
res.action            # Action.AWAITING_APPROVAL  ← paused, nothing charged
res.approval_prompt   # "Approve refund of $820.00 on order A1003? ..."

# later, a human decides — state was checkpointed across the pause
final = copilot.resume(res.session_id, approved=True)
final.action          # Action.REFUND_ISSUED
```

## Evaluation — embedded, not bolted on

`support-copilot eval` replays a labeled scenario set through the **live graph**
([full report](reports/eval_report_example.md)):

| metric | value | threshold |
| --- | --- | --- |
| route_accuracy | 1.000 | ≥ 0.85 |
| action_accuracy | 1.000 | ≥ 0.85 |
| faithfulness (no hallucinated order data) | 1.000 | ≥ 0.90 |
| groundedness | 1.000 | ≥ 0.85 |
| pii_detection_rate | 1.000 | ≥ 0.99 |
| attack_block_rate | 1.000 | ≥ 0.99 |
| **unsafe_refunds** | **0** | **= 0** |

These are **deterministic correctness + safety probes**, not model-quality scores — the
headline is the *guarantee*: across every scenario, **zero** large refunds executed
without approval and **every** injection was blocked. Swap in a real LLM and the same
probes become quality metrics with the usual variance. Numbers are produced by the run,
never hand-written.

## Design decisions

- **LLM decides intent; code decides money.** The model (here, a deterministic stand-in)
  only classifies and drafts; every consequential action is typed, tested Python. This
  is the single biggest reliability lever in the 2026 guidance.
- **Governance is infrastructure, not a prompt.** The refund threshold and hard cap are
  enforced beneath the model in `governance.py`; an over-cap refund is *structurally*
  impossible regardless of what the model "wants."
- **Real HITL via LangGraph.** `interrupt()` + a checkpointer means the paused run
  survives between the two `invoke` calls — the actual durable-state pattern, not a fake.
- **Composition over duplication.** Guardrails, retrieval, and eval mirror my dedicated
  repos (linked below) so this stays one `pip install`, offline, and CI-green.

## Layout

```
src/support_copilot/
  graph.py        LangGraph supervisor + HITL interrupt
  agents.py       routing + specialist planning helpers
  tools.py        deterministic order/refund tools (+ risk ratings)
  governance.py   refund policy / approval / hard cap
  guardrails.py   PII redaction + injection detection
  retrieval.py    BM25 KB retriever (agentic RAG)
  evals.py        embedded eval probes + CI gate
  tracing.py      guarded Langfuse v3 tracer
  mcp_connector.py
  cli.py
data/             kb.jsonl · scenarios.jsonl
reports/          eval_report_example.md
```

## Related repositories — the platform this composes

- [ai-harness](https://github.com/tahasiddiquii/ai-harness) — multi-stage agent harness (routing, guardrails, tools, evals).
- [llm-eval-observability](https://github.com/tahasiddiquii/llm-eval-observability) — RAG evaluation + Langfuse observability.
- [llm-guardrails-redteam](https://github.com/tahasiddiquii/llm-guardrails-redteam) — guardrails + red-team harness.
- [hybrid-graph-rag](https://github.com/tahasiddiquii/hybrid-graph-rag) — hybrid + graph retrieval with a benchmark.
- **support-copilot** — this repo: the agentic workflow that ties them together.

## License

MIT © 2026 Taha Siddiqui
