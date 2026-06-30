"""support-copilot — a production customer-support agentic workflow.

A LangGraph supervisor triages an incoming message, hands off to a specialist
sub-agent, and runs deterministic tools. Irreversible / high-value actions (large
refunds) pause for human approval. Guardrails wrap input and output, every run is
traceable in Langfuse, and an embedded eval suite gates CI.

Runs fully offline with a deterministic provider — zero API keys required.
"""

from __future__ import annotations

from support_copilot.config import Settings, get_settings
from support_copilot.graph import SupportCopilot
from support_copilot.schemas import (
    Action,
    Department,
    Resolution,
    RiskLevel,
    SupportTurn,
)

__version__ = "0.1.0"

__all__ = [
    "Action",
    "Department",
    "Resolution",
    "RiskLevel",
    "Settings",
    "SupportCopilot",
    "SupportTurn",
    "__version__",
    "get_settings",
]
