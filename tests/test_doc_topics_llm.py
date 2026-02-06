import asyncio
import json

from langchain_core.messages import AIMessage, HumanMessage

from app.nodes.doc_topics import doc_topics_node
from app.utils import llm_factory


class _FakeLLM:
    def __init__(self, response_content: str, captured: dict):
        self._response_content = response_content
        self._captured = captured

    async def ainvoke(self, messages):
        self._captured["prompt"] = messages[-1].content
        return AIMessage(content=self._response_content)


def test_doc_topics_node_prefers_context_text_over_message(monkeypatch):
    captured = {}
    fake_json = json.dumps(
        {
            "topics": [{"label": "finance", "score": 0.95}],
            "documentId": "doc-002",
            "mode": "fast",
        }
    )
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    state = {
        "messages": [HumanMessage(content="ignored")],
        "context": {
            "task": "doc_topics",
            "text": "budget invoice compliance audit access",
            "topK": 5,
            "language": "en",
            "mode": "fast",
            "documentId": "doc-002",
        },
        "doc_topics_request": {"text": "ignored"},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_topics_node(state))

    assert result.get("error") is None
    assert result["doc_topics_request"]["text"] == "budget invoice compliance audit access"
    assert "budget invoice compliance audit access" in captured["prompt"]


def test_doc_topics_node_returns_valid_json_schema(monkeypatch):
    captured = {}
    fake_json = json.dumps(
        {
            "topics": [
                {"label": "finance", "score": 0.91},
                {"label": "legal", "score": 0.84},
            ],
            "documentId": "doc-xyz",
            "mode": "fast",
        }
    )
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    state = {
        "messages": [HumanMessage(content="ignored")],
        "context": {"task": "doc_topics", "text": "budget invoice compliance regulation audit"},
        "doc_topics_request": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_topics_node(state))

    assert result.get("error") is None
    payload = json.loads(result["response"])
    assert set(payload.keys()) == {"topics", "documentId", "mode"}
    assert isinstance(payload["topics"], list)
    assert payload["topics"]
    assert payload["topics"][0]["label"] != "ignored"

def test_doc_topics_node_rejects_invalid_topics_payload(monkeypatch):
    captured = {}
    fake_json = json.dumps(
        {
            "topics": "not-a-list",
            "documentId": "doc-xyz",
            "mode": "fast",
        }
    )
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    state = {
        "messages": [HumanMessage(content="ignored")],
        "context": {"task": "doc_topics", "text": "budget invoice compliance regulation audit"},
        "doc_topics_request": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_topics_node(state))

    assert result.get("error") == "Document topic detection failed"


def test_doc_topics_node_errors_on_empty_text():
    state = {
        "messages": [HumanMessage(content="")],
        "context": {},
        "doc_topics_request": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_topics_node(state))

    assert result.get("error") == "Document topic detection requires non-empty text"


def test_doc_topics_node_filters_missing_label(monkeypatch):
    captured = {}
    fake_json = json.dumps(
        {
            "topics": [
                {"score": 0.5},
                {"label": "football", "score": 0.8},
            ],
            "documentId": None,
            "mode": "fast",
        }
    )
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    state = {
        "messages": [HumanMessage(content="ignored")],
        "context": {"task": "doc_topics", "text": "football culture economy"},
        "doc_topics_request": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_topics_node(state))

    assert result.get("error") is None
    payload = json.loads(result["response"])
    assert all("label" in t for t in payload["topics"])


def test_doc_topics_node_fixes_mojibake(monkeypatch):
    captured = {}
    fake_json = json.dumps(
        {
            "topics": [{"label": "sÃ©curitÃ© informatique", "score": 0.9}],
            "documentId": None,
            "mode": "fast",
        }
    )
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    state = {
        "messages": [HumanMessage(content="ignored")],
        "context": {"task": "doc_topics", "text": "security audit"},
        "doc_topics_request": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_topics_node(state))

    payload = json.loads(result["response"])
    assert payload["topics"][0]["label"] == "sécurité informatique"


def test_doc_topics_node_prefers_context_text_without_task(monkeypatch):
    captured = {}
    fake_json = json.dumps(
        {
            "topics": [{"label": "compliance", "score": 0.9}],
            "documentId": None,
            "mode": "fast",
        }
    )
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    message_text = "Analyse ce document et donne les topics importants."
    doc_text = (
        "Budget planning invoice reconciliation compliance obligations "
        "audit trail and access controls for finance."
    )
    state = {
        "messages": [HumanMessage(content=message_text)],
        "context": {"text": doc_text},
        "doc_topics_request": {"text": message_text, "topK": 5, "language": "fr", "mode": "fast"},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_topics_node(state))

    assert result.get("error") is None
    assert result["doc_topics_request"]["text"] == doc_text
    assert doc_text in captured["prompt"]
    assert message_text not in captured["prompt"]
