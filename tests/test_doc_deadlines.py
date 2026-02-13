"""Tests for the doc_deadlines node (deadline detection and extraction)."""
import asyncio
import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.utils import llm_factory
from app.nodes.doc_deadlines import doc_deadlines_node


# ---------------------------------------------------------------------------
# Fake LLM (same pattern as test_doc_structure.py)
# ---------------------------------------------------------------------------

class _FakeLLM:
    """Mock LLM that returns predetermined response and captures prompt."""

    def __init__(self, response_content: str, captured: dict):
        self._response_content = response_content
        self._captured = captured

    async def ainvoke(self, messages):
        self._captured["prompt"] = messages[-1].content
        return AIMessage(content=self._response_content)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_state(text=None, context_text=None, task=None, urgency_threshold=None):
    """Build a minimal AgentState dict for testing."""
    context = {}
    if context_text is not None:
        context["text"] = context_text
    if task is not None:
        context["task"] = task
    if urgency_threshold is not None:
        context["urgency_threshold"] = urgency_threshold

    state = {
        "messages": [HumanMessage(content=text or "extract deadlines")],
        "context": context,
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b"}},
    }
    return state


def _fake_deadlines_json(deadlines=None):
    """Build a valid LLM response JSON."""
    if deadlines is None:
        deadlines = [
            {
                "date": "2026-03-15",
                "description": "Soumission du rapport final",
                "urgency": "high",
                "context": "Le rapport doit etre remis avant le 15 mars",
                "confidence": 0.92,
            },
            {
                "date": "2026-04-01",
                "description": "Revue de code trimestrielle",
                "urgency": "medium",
                "context": "La revue de code est prevue pour le 1er avril",
                "confidence": 0.85,
            },
        ]
    return json.dumps({
        "deadlines": deadlines,
        "metadata": {
            "total_deadlines": len(deadlines),
            "has_deadlines": len(deadlines) > 0,
        },
    })


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestDocDeadlinesNode:
    """Tests for doc_deadlines_node."""

    def test_extracts_valid_deadlines(self, monkeypatch):
        """Node extracts and normalizes deadlines from LLM response."""
        captured = {}
        monkeypatch.setattr(
            llm_factory, "get_llm", lambda _: _FakeLLM(_fake_deadlines_json(), captured)
        )

        state = _make_state(context_text="Le rapport doit etre remis avant le 15 mars.")
        result = asyncio.run(doc_deadlines_node(state))

        assert result.get("error") is None
        doc_result = result["doc_deadlines_result"]
        assert doc_result["metadata"]["total_deadlines"] == 2
        assert doc_result["metadata"]["has_deadlines"] is True
        assert doc_result["deadlines"][0]["urgency"] == "high"
        assert doc_result["deadlines"][0]["date"] == "2026-03-15"
        assert doc_result["deadlines"][1]["urgency"] == "medium"

    def test_prefers_context_text(self, monkeypatch):
        """Node uses context.text over message content."""
        captured = {}
        monkeypatch.setattr(
            llm_factory, "get_llm", lambda _: _FakeLLM(_fake_deadlines_json(), captured)
        )

        state = _make_state(
            text="ignored message",
            context_text="Le rapport doit etre remis avant le 15 mars.",
        )
        result = asyncio.run(doc_deadlines_node(state))

        assert result.get("error") is None
        assert "Le rapport" in captured["prompt"]
        assert "ignored message" not in captured["prompt"]

    def test_errors_on_empty_text(self):
        """Node returns error when no text is provided."""
        state = {
            "messages": [],
            "context": {},
            "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b"}},
        }
        result = asyncio.run(doc_deadlines_node(state))
        assert result.get("error") is not None
        assert "non-empty text" in result["error"].lower() or "requires" in result["error"].lower()

    def test_filters_invalid_urgency(self, monkeypatch):
        """Node normalizes invalid urgency values to 'low'."""
        deadlines = [
            {
                "date": "2026-06-01",
                "description": "Valid deadline",
                "urgency": "SUPER_URGENT",  # invalid
                "context": "Some context",
                "confidence": 0.8,
            },
            {
                "date": "2026-07-01",
                "description": "Another deadline",
                "urgency": "high",  # valid
                "context": "More context",
                "confidence": 0.9,
            },
        ]
        captured = {}
        monkeypatch.setattr(
            llm_factory, "get_llm",
            lambda _: _FakeLLM(_fake_deadlines_json(deadlines), captured),
        )

        state = _make_state(context_text="Some document with deadlines.")
        result = asyncio.run(doc_deadlines_node(state))

        assert result.get("error") is None
        doc_result = result["doc_deadlines_result"]
        # Invalid urgency normalized to "low"
        assert doc_result["deadlines"][0]["urgency"] == "low"
        assert doc_result["deadlines"][1]["urgency"] == "high"

    def test_applies_urgency_threshold(self, monkeypatch):
        """Node filters deadlines below the urgency threshold."""
        deadlines = [
            {
                "date": "2026-03-15",
                "description": "Urgent deadline",
                "urgency": "high",
                "context": "Important",
                "confidence": 0.9,
            },
            {
                "date": "2026-12-01",
                "description": "Low priority deadline",
                "urgency": "low",
                "context": "Not urgent",
                "confidence": 0.7,
            },
        ]
        captured = {}
        monkeypatch.setattr(
            llm_factory, "get_llm",
            lambda _: _FakeLLM(_fake_deadlines_json(deadlines), captured),
        )

        # Set threshold to "medium" — only medium/high/critical should pass
        state = _make_state(
            context_text="Document with mixed deadlines.",
            urgency_threshold="medium",
        )
        result = asyncio.run(doc_deadlines_node(state))

        assert result.get("error") is None
        doc_result = result["doc_deadlines_result"]
        # Only "high" passes (low is filtered out)
        assert doc_result["metadata"]["total_deadlines"] == 1
        assert doc_result["deadlines"][0]["urgency"] == "high"

    def test_urgency_summary_computed(self, monkeypatch):
        """Node computes urgency_summary in metadata."""
        captured = {}
        monkeypatch.setattr(
            llm_factory, "get_llm", lambda _: _FakeLLM(_fake_deadlines_json(), captured)
        )

        state = _make_state(context_text="Document with deadlines.")
        result = asyncio.run(doc_deadlines_node(state))

        assert result.get("error") is None
        summary = result["doc_deadlines_result"]["metadata"]["urgency_summary"]
        assert summary["high"] == 1
        assert summary["medium"] == 1
        assert summary["critical"] == 0
        assert summary["low"] == 0


class TestDocDeadlinesDecisionRouting:
    """Tests for decision node routing to doc_deadlines."""

    def test_keyword_fallback_routes_to_deadlines(self):
        """Keyword fallback detects deadline-related keywords."""
        from app.nodes.decision import _keyword_fallback

        assert _keyword_fallback("quelles sont les deadlines")["route"] == "doc_deadlines"
        assert _keyword_fallback("extraire les dates limites")["route"] == "doc_deadlines"
        assert _keyword_fallback("trouve les echeances")["route"] == "doc_deadlines"

    def test_deterministic_routing(self):
        """Decision node routes deterministically when task=doc_deadlines."""
        from app.nodes.decision import decision_node

        state = {
            "messages": [HumanMessage(content="extract deadlines")],
            "context": {"task": "doc_deadlines", "text": "Some document"},
            "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b"}},
        }
        result = asyncio.run(decision_node(state))

        assert result["route_key"] == "doc_deadlines"
        assert result["needs_mcp_tools"] is False
        assert "doc_deadlines_request" in result
