import asyncio
import json
from unittest.mock import MagicMock, AsyncMock, patch

from langchain_core.messages import AIMessage, HumanMessage

from app.nodes.decision import decision_node
from app.utils import llm_factory


class _RouterLLM:
    """Mock LLM for teammate's _route_with_llm (doc_topics / weather)."""
    def __init__(self, route: str, tool=None):
        self._route = route
        self._tool = tool

    async def ainvoke(self, messages):
        return AIMessage(
            content=json.dumps(
                {"route": self._route, "tool": self._tool, "confidence": 0.9}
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


def test_decision_llm_routes_to_mcp_weather(monkeypatch):
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _RouterLLM("mcp_tools", "weather"))
    state = {
        "messages": [HumanMessage(content="what's the weather in paris")],
        "context": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    with _mock_web_calendar_no_tool():
        result = asyncio.run(decision_node(state))

    assert result["needs_mcp_tools"] is True
    assert result["mcp_tools_needed"][0]["name"] == "weather"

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
