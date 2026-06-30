# Agent / contributor guide

Orientation for an AI agent or new contributor working in this repo.

## What this is

A customer-support agentic workflow built to the 2026 production-agent playbook:
a LangGraph supervisor routes a message to a specialist, deterministic tools take
action, and high-value refunds pause for human approval. **Fully offline by default —
no API keys, no network.** The provider is a deterministic stand-in so routing, tool
results, and the eval are reproducible bit-for-bit.

## Layout

```
src/support_copilot/
  graph.py        LangGraph StateGraph: guard_input -> triage -> retrieve -> act
                  -> refund_gate (interrupt) -> compose -> guard_output
  agents.py       routing + specialist planning (pure helpers)
  tools.py        deterministic order/refund tools + risk ratings
  governance.py   refund policy: auto / approve / deny + hard cap
  guardrails.py   PII redaction + injection detection
  retrieval.py    BM25 KB retriever (agentic RAG)
  evals.py        embedded eval probes + CI gate (THRESHOLDS)
  tracing.py      guarded Langfuse v3 tracer (no-op without keys)
  mcp_connector.py
  cli.py          chat / eval / demo / mcp
data/             kb.jsonl · scenarios.jsonl
tests/            one file per module
reports/          eval_report_example.md (committed proof)
```

## Conventions

- Python 3.11+ (CI pins 3.12). `from __future__ import annotations` at the top of
  every module. Lint/format with ruff (`make fmt`, `make lint`); line length 110.
- The LLM decides intent and drafts text only. **Anything consequential — money, order
  lookups — is typed, tested Python in `tools.py`.** Do not move that logic into a prompt.
- Governance thresholds live in `config.py` / `governance.py`, enforced beneath the
  model. An over-cap refund must remain structurally impossible.
- **Never hand-write metrics.** Every number in the README/report is produced by
  `evaluate()`. If you change behavior, regenerate the report (`make report`) and update
  the README to match.

## Definition of done

```bash
make lint   # ruff clean
make test   # all tests pass
make eval   # gate exits 0 (zero unsafe refunds, all injections blocked)
```

The same three checks run in CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)).

## Extending

- Real model: set `SUPPORT_PROVIDER=openai` and implement the draft step in
  `provider._CloudProvider.draft_reply` (the classification stays deterministic).
- New specialist: add a `Department`, extend `plan_tools`, add scenarios + a test.
- New guardrail / metric: add it, wire a threshold in `evals.THRESHOLDS`, add a test.
