"""KB retrieval for agentic RAG."""

from __future__ import annotations

from support_copilot.retrieval import KnowledgeBase


def test_search_returns_relevant_article():
    kb = KnowledgeBase()
    hits = kb.search("how do I reset my password", k=3)
    assert "password-reset" in [h.doc_id for h in hits]


def test_search_respects_k():
    kb = KnowledgeBase()
    assert len(kb.search("refund policy for delivered orders", k=2)) <= 2


def test_refund_query_finds_refund_policy():
    kb = KnowledgeBase()
    hits = kb.search("I want a refund", k=3)
    assert "refunds-policy" in [h.doc_id for h in hits]
