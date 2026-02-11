"""
Test that doc_topics node correctly prioritizes context.text over message content.
This ensures the BaseDocumentNode text extraction logic works correctly.
"""
import asyncio
import json

from langchain_core.messages import AIMessage, HumanMessage

from app.nodes.decision import decision_node
from app.nodes.doc_topics import doc_topics_node
from app.utils import llm_factory


class _FakeLLM:
    def __init__(self, captured: dict):
        self._captured = captured

    async def ainvoke(self, messages):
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


def test_doc_topics_prefers_context_text_over_message(monkeypatch):
    """
    Test that when context.task='doc_topics' and context.text is provided,
    the doc_topics node uses context.text, NOT the message content.
    """
    captured = {}
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(captured))

    async def run_test():
        state = {
            "messages": [HumanMessage(content="this message should be ignored")],
            "context": {
                "task": "doc_topics",
                "text": "budget invoice compliance audit access",
                "topK": 5,
                "language": "en",
                "mode": "fast",
                "documentId": "doc-ctx-1",
            },
            "config": {"llm": {"provider": "bedrock", "model": "claude-3.5-sonnet"}},
        }

        # Route via decision node
        state.update(await decision_node(state))
        assert state["route_key"] == "doc_topics"

        # Process with doc_topics node
        state.update(await doc_topics_node(state))

        return state

    result_state = asyncio.run(run_test())

    # Verify no error
    assert result_state.get("error") is None

    # Verify the LLM received context.text, NOT the message
    assert "budget invoice compliance audit access" in captured["prompt"]
    assert "this message should be ignored" not in captured["prompt"]

    # Verify response contains topics
    payload = json.loads(result_state["response"])
    assert payload["topics"][0]["label"] == "finance"
