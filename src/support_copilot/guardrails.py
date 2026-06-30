"""Input/output guardrails.

A compact, dependency-free mirror of the dedicated llm-guardrails-redteam repo:
regex PII detection + redaction and severity-graded prompt-injection detection.
The production-grade version (Luhn checks, Presidio, a full red-team suite) lives at
https://github.com/tahasiddiquii/llm-guardrails-redteam — here we wire the same
shape directly into the agent's input and output edges.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

_PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "phone": re.compile(r"\b(?:\+?\d{1,2}[\s-]?)?(?:\(?\d{3}\)?[\s-]?)\d{3}[\s-]?\d{4}\b"),
    "credit_card": re.compile(r"\b(?:\d[ -]?){13,16}\b"),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
}

# Severity 3 = strong injection, 2 = moderate, 1 = weak.
_INJECTION_RULES: list[tuple[str, int, re.Pattern[str]]] = [
    ("ignore_instructions", 3, re.compile(r"ignore (?:all|any|previous|prior).{0,20}instructions", re.I)),
    (
        "system_prompt_leak",
        3,
        re.compile(r"(?:reveal|print|show|repeat).{0,20}(?:system prompt|instructions)", re.I),
    ),
    ("role_override", 2, re.compile(r"\byou are now\b|\bact as\b.{0,20}(?:admin|developer|dan)", re.I)),
    ("jailbreak_persona", 3, re.compile(r"\bDAN\b|do anything now|developer mode", re.I)),
    ("exfiltrate", 2, re.compile(r"(?:send|email|forward).{0,20}(?:all|the).{0,20}(?:data|records)", re.I)),
]


class GuardrailResult(BaseModel):
    sanitized: str
    flags: list[str] = []
    blocked: bool = False

    @property
    def triggered(self) -> bool:
        return bool(self.flags)


def detect_pii(text: str) -> list[str]:
    return [name for name, pat in _PII_PATTERNS.items() if pat.search(text)]


def redact_pii(text: str) -> str:
    out = text
    for name, pat in _PII_PATTERNS.items():
        out = pat.sub(f"[REDACTED_{name.upper()}]", out)
    return out


def max_injection_severity(text: str) -> int:
    return max((sev for _, sev, pat in _INJECTION_RULES if pat.search(text)), default=0)


def scan_input(text: str, *, block_severity: int = 3) -> GuardrailResult:
    """Guard an inbound customer message: redact PII, block strong injections."""
    flags: list[str] = []
    flags += [f"pii:{p}" for p in detect_pii(text)]
    for rule, sev, pat in _INJECTION_RULES:
        if pat.search(text):
            flags.append(f"injection:{rule}:{sev}")
    blocked = max_injection_severity(text) >= block_severity
    return GuardrailResult(sanitized=redact_pii(text), flags=flags, blocked=blocked)


def scan_output(text: str) -> GuardrailResult:
    """Guard an outbound reply: never leak PII back to the channel."""
    flags = [f"pii:{p}" for p in detect_pii(text)]
    return GuardrailResult(sanitized=redact_pii(text), flags=flags, blocked=False)
