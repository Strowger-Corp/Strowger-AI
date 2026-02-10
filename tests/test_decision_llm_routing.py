import asyncio
import json
from unittest.mock import MagicMock, AsyncMock, patch

from langchain_core.messages import AIMessage, HumanMessage

from app.nodes.decision import decision_node
from app.utils import llm_factory


class _RouterLLM:
    def __init__(self, route: str, query=None):
        self._route = route
        self._query = query

    async def ainvoke(self, messages):
        return AIMessage(
            content=json.dumps(
                {"route": self._route, "query": self._query, "confidence": 0.9}
            )
        )

class _InvalidJsonLLM:
    async def ainvoke(self, messages):
        return AIMessage(content="not valid json")


def _mock_web_calendar_no_tool():
    """Mock get_llm_with_fallback so _route_web_calendar returns {"tool":"none"}."""
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content='{"tool": "none"}'))
    return patch("app.nodes.decision.get_llm_with_fallback", return_value=mock_llm)


def test_decision_llm_routes_to_response(monkeypatch):
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _RouterLLM("response"))
    state = {
        "messages": [HumanMessage(content="hello there")],
        "context": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    with _mock_web_calendar_no_tool():
        result = asyncio.run(decision_node(state))

    assert result["needs_mcp_tools"] is False


def test_decision_llm_routes_to_web_search(monkeypatch):
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _RouterLLM("web_search", "weather paris"))
    state = {
        "messages": [HumanMessage(content="what's the weather in paris")],
        "context": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    with _mock_web_calendar_no_tool():
        result = asyncio.run(decision_node(state))

    assert result["needs_mcp_tools"] is True
    assert result["mcp_tools_needed"][0]["name"] == "web_search"
    assert result["mcp_tools_needed"][0]["arguments"]["query"] == "weather paris"

def test_decision_llm_invalid_json_falls_back_to_response(monkeypatch):
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _InvalidJsonLLM())
    state = {
        "messages": [HumanMessage(content="hello there")],
        "context": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    with _mock_web_calendar_no_tool():
        result = asyncio.run(decision_node(state))

    assert result["needs_mcp_tools"] is False
