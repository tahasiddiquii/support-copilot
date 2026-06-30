# Architecture

How a customer message flows through the system, and why each piece exists.

## Request lifecycle

```mermaid
flowchart TD
    A([customer message]) --> GI[guard_input]
    GI -->|injection ≥ sev3| BL[blocked → safe reply]
    GI -->|ok, PII redacted| TRI[triage / supervisor]
    TRI --> RET[retrieve · agentic RAG]
    RET --> ACT[specialist acts · deterministic tools]
    ACT --> RG[refund_gate]
    RG --> CMP[compose grounded reply]
    CMP --> GO[guard_output]
    GO --> Z([response + audit trail])
```

Every node is a function in [graph.py](../src/support_copilot/graph.py); the edges are
the request lifecycle. The graph is compiled with a `MemorySaver` checkpointer so a run
paused for human approval can be resumed later.

## Why a supervisor + specialists

The 2026 production guidance (OpenAI, MLflow, IBM) is consistent: modular multi-agent
designs with a routing layer beat monolithic prompts on reliability and
maintainability. The supervisor (`triage`) classifies intent and routes to a department;
each specialist owns a narrow set of tools. Swapping or upgrading one specialist doesn't
touch the rest.

## Why money is deterministic code

LLMs are great at intent, bad at being a system of record. Order lookups and refunds run
in typed, testable Python ([tools.py](../src/support_copilot/tools.py)) with a
ground-truth order book, so a reply that states an order status can be *checked* against
what the tool actually returned — that's the faithfulness probe.

## The governance layer (the important part)

`refund_gate` consults [governance.py](../src/support_copilot/governance.py):

| Amount | Disposition | Mechanism |
| --- | --- | --- |
| ≤ auto-approve threshold | `AUTO` | execute immediately |
| threshold – hard cap | `APPROVE` | `interrupt()` → pause for a human |
| > hard cap | `DENY` | structurally refused |

Because the threshold and cap are enforced *beneath* the model, no prompt — benign or
adversarial — can cause a large refund to execute without a human. That guarantee is
what the `unsafe_refunds == 0` gate verifies on every CI run.

## Evaluation in the loop

[evals.py](../src/support_copilot/evals.py) replays a labeled scenario set through the
live graph and scores routing, action correctness, faithfulness, groundedness, PII
capture, attack blocking, and the safety invariant. It's the same suite locally
(`make eval`) and in CI — evaluation as a gate, not an afterthought.

## Observability

[tracing.py](../src/support_copilot/tracing.py) wraps each turn in a Langfuse trace
using the current v3+ SDK API (`start_as_current_span` / `score_current_trace`), guarded
so the absence of keys is a silent no-op. With keys set, every turn and its
resolution score show up in the Langfuse UI.
