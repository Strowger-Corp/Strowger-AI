import asyncio

from langchain_core.messages import AIMessage, HumanMessage

from app.nodes.doc_topics import doc_topics_node
from app.utils import llm_factory


class _NonJsonLLM:
    async def ainvoke(self, messages):
        return AIMessage(content="this is not valid json output")


def _build_state():
    return {
        "messages": [HumanMessage(content="ignored")],
        "context": {
            "task": "doc_topics",
            "text": "budget invoice compliance audit access",
        },
        "doc_topics_request": {},
        "config": {
            "llm": {
                "provider": "ollama",
                "model": "llama3.1:8b",
                "base_url": "http://127.0.0.1:11434",
            }
        },
    }


def test_doc_topics_error_includes_details_when_debug_enabled(monkeypatch):
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _NonJsonLLM())
    monkeypatch.setenv("DEBUG", "1")

    result = asyncio.run(doc_topics_node(_build_state()))

    assert result["error"].startswith("Document topic detection failed:")
    assert "No JSON object found" in result["error"]


def test_doc_topics_error_is_generic_without_debug(monkeypatch):
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _NonJsonLLM())
    monkeypatch.delenv("DEBUG", raising=False)

    result = asyncio.run(doc_topics_node(_build_state()))

    assert result["error"] == "Document topic detection failed"
