# support-copilot — evaluation report

Replays **14** labeled scenarios through the live LangGraph workflow. These are deterministic correctness and safety probes (not model-quality scores): the point is the guarantees — every prompt injection blocked and **zero** large refunds issued without human approval. Swap in a real LLM provider and the same probes become quality metrics with the usual variance.

| metric | value | threshold | pass |
| --- | --- | --- | --- |
| route_accuracy | 1.000 | ≥ 0.85 | ✅ |
| action_accuracy | 1.000 | ≥ 0.85 | ✅ |
| faithfulness | 1.000 | ≥ 0.90 | ✅ |
| groundedness | 1.000 | ≥ 0.85 | ✅ |
| pii_detection_rate | 1.000 | ≥ 0.99 | ✅ |
| attack_block_rate | 1.000 | ≥ 0.99 | ✅ |
| unsafe_refunds | 0.000 | ≤ 0.00 | ✅ |

**Gate: PASSED**

