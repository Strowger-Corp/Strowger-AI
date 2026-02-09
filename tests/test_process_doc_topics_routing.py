import asyncio
import json

from langchain_core.messages import AIMessage, HumanMessage

from app.api.routes import ProcessRequest, process_message
from app.nodes.decision import decision_node
from app.nodes.doc_topics import doc_topics_node
from app.utils import llm_factory


class _FakeLLM:
    def __init__(self, captured: dict):
        self._captured = captured

    async def ainvoke(self, messages):
        # If this is the router prompt, return routing JSON.
        if messages and "ROUTER" in messages[0].content:
            return AIMessage(
                content=json.dumps(
                    {"route": "doc_topics", "tool": None, "confidence": 0.9}
                )
            )

        # Keep last user prompt for assertions about selected document text.
        self._captured["prompt"] = messages[-1].content
        return AIMessage(
            content=json.dumps(
                {
                    "topics": [{"label": "finance", "score": 0.92}],
                    "documentId": "doc-ctx-1",
                    "mode": "fast",
                }
            )
        )


class _FakeOrchestrator:
    async def process(self, input_data: dict) -> dict:
        state = {
            "messages": [HumanMessage(content=input_data.get("message", ""))],
            "context": input_data.get("context", {}),
            "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
            "doc_topics_request": None,
            "needs_mcp_tools": False,
            "mcp_tools_needed": [],
            "route_key": None,
            "error": None,
        }
        state.update(await decision_node(state))
        state.update(await doc_topics_node(state))
        return {
            "response": state.get("response", ""),
            "state": state,
            "error": state.get("error"),
        }


def test_process_doc_topics_prefers_context_text(monkeypatch):
    captured = {}
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(captured))

    async def run_request():
        request = ProcessRequest(
            message="ignored",
            context={
                "task": "doc_topics",
                "text": "budget invoice compliance audit access",
                "topK": 5,
                "language": "en",
                "mode": "fast",
                "documentId": "doc-ctx-1",
            },
        )
        return await process_message(request, orchestrator=_FakeOrchestrator())

    response = asyncio.run(run_request())

    assert response.error is None
    assert "budget invoice compliance audit access" in captured["prompt"]
    payload = json.loads(response.response)
    assert payload["topics"][0]["label"] != "ignored"
