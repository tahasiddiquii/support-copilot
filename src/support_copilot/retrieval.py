"""Knowledge-base retrieval for agentic RAG.

A compact BM25-style keyword retriever over the help-center KB, mirroring the
dedicated hybrid-graph-rag repo (BM25 + dense + RRF + reranking):
https://github.com/tahasiddiquii/hybrid-graph-rag . Specialists ground their replies
on the passages returned here so answers stay faithful to documented policy.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from support_copilot.schemas import Citation

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "to", "of", "and", "or", "is", "are", "for", "in", "on", "my", "i", "you"}


def _tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


def _kb_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "kb.jsonl"


class KnowledgeBase:
    """Tiny BM25 index over help-center articles."""

    def __init__(self, docs: list[dict] | None = None) -> None:
        self.docs = docs if docs is not None else self._load()
        self._corpus = [_tokens(d["title"] + " " + d["body"]) for d in self.docs]
        self._avgdl = (sum(len(c) for c in self._corpus) / len(self._corpus)) if self._corpus else 0.0
        self._df: dict[str, int] = {}
        for c in self._corpus:
            for term in set(c):
                self._df[term] = self._df.get(term, 0) + 1

    @staticmethod
    def _load() -> list[dict]:
        path = _kb_path()
        with path.open() as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def _idf(self, term: str) -> float:
        n = len(self._corpus)
        df = self._df.get(term, 0)
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def search(self, query: str, k: int = 3, *, k1: float = 1.5, b: float = 0.75) -> list[Citation]:
        q = _tokens(query)
        scored: list[tuple[float, dict]] = []
        for doc, tokens in zip(self.docs, self._corpus, strict=True):
            dl = len(tokens) or 1
            score = 0.0
            for term in q:
                tf = tokens.count(term)
                if not tf:
                    continue
                num = tf * (k1 + 1)
                den = tf + k1 * (1 - b + b * dl / (self._avgdl or 1))
                score += self._idf(term) * num / den
            if score > 0:
                scored.append((score, doc))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [Citation(doc_id=d["id"], title=d["title"]) for _, d in scored[:k]]
