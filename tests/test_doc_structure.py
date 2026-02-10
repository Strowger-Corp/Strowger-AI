import asyncio
import json

from langchain_core.messages import AIMessage, HumanMessage

from app.nodes.doc_structure import doc_structure_node
from app.utils import llm_factory


class _FakeLLM:
    def __init__(self, response_content: str, captured: dict):
        self._response_content = response_content
        self._captured = captured

    async def ainvoke(self, messages):
        self._captured["prompt"] = messages[-1].content
        return AIMessage(content=self._response_content)


def test_doc_structure_node_prefers_context_text_over_message(monkeypatch):
    """Test that context.text takes priority over message content."""
    captured = {}
    fake_json = json.dumps({
        "structure": [
            {"type": "heading", "level": 1, "text": "Financial Report", "position": 0},
            {"type": "paragraph", "text": "This is the content.", "position": 1}
        ],
        "metadata": {
            "total_elements": 2,
            "word_count": 50,
            "has_structure": True
        }
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    state = {
        "messages": [HumanMessage(content="ignored message")],
        "context": {
            "task": "doc_structure",
            "text": "# Financial Report\nThis is the content.",
            "mode": "fast",
            "language": "en",
            "detail_level": "medium"
        },
        "doc_structure_request": {"text": "ignored"},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_structure_node(state))

    assert result.get("error") is None
    assert result["doc_structure_request"]["text"] == "# Financial Report\nThis is the content."
    assert "# Financial Report" in captured["prompt"]
    assert "ignored message" not in captured["prompt"]


def test_doc_structure_node_returns_valid_json_schema(monkeypatch):
    """Test that output follows expected JSON schema."""
    captured = {}
    fake_json = json.dumps({
        "structure": [
            {"type": "heading", "level": 1, "text": "Title", "position": 0},
            {"type": "paragraph", "text": "Content here.", "position": 1},
            {"type": "list", "list_type": "bullet", "items": ["Item 1", "Item 2"], "position": 2},
            {"type": "quote", "text": "Quote text", "position": 3}
        ],
        "metadata": {
            "total_elements": 4,
            "word_count": 120,
            "has_structure": True
        }
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    state = {
        "messages": [HumanMessage(content="ignored")],
        "context": {"task": "doc_structure", "text": "# Title\nContent here.\n- Item 1\n- Item 2\n> Quote text"},
        "doc_structure_request": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_structure_node(state))

    assert result.get("error") is None
    payload = json.loads(result["response"])
    assert set(payload.keys()) == {"structure", "metadata"}
    assert isinstance(payload["structure"], list)
    assert len(payload["structure"]) == 4
    assert payload["metadata"]["has_structure"] is True
    assert payload["metadata"]["total_elements"] == 4


def test_doc_structure_node_errors_on_empty_text():
    """Test that empty text returns an error."""
    state = {
        "messages": [HumanMessage(content="")],
        "context": {},
        "doc_structure_request": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_structure_node(state))

    assert result.get("error") == "DocStructureNode requires non-empty text"


def test_doc_structure_node_filters_invalid_elements(monkeypatch):
    """Test that invalid elements are filtered out during normalization."""
    captured = {}
    fake_json = json.dumps({
        "structure": [
            {"type": "heading", "level": 1, "text": "Valid Heading", "position": 0},
            {"type": "invalid_type", "text": "Should be removed", "position": 1},
            {"type": "heading", "level": 5, "text": "Invalid level", "position": 2},  # level > 3
            {"type": "paragraph", "text": "", "position": 3},  # empty text
            {"type": "list", "items": [], "position": 4},  # empty items
            {"type": "paragraph", "text": "Valid paragraph", "position": 5}
        ],
        "metadata": {
            "total_elements": 6,
            "word_count": 100,
            "has_structure": True
        }
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    state = {
        "messages": [HumanMessage(content="ignored")],
        "context": {"task": "doc_structure", "text": "Some document text"},
        "doc_structure_request": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_structure_node(state))

    assert result.get("error") is None
    payload = json.loads(result["response"])
    # Only 2 valid elements should remain
    assert len(payload["structure"]) == 2
    assert payload["structure"][0]["text"] == "Valid Heading"
    assert payload["structure"][1]["text"] == "Valid paragraph"
    assert payload["metadata"]["total_elements"] == 2


def test_doc_structure_node_sorts_and_recalculates_positions(monkeypatch):
    """Test that elements are sorted by position and recalculated to be sequential."""
    captured = {}
    fake_json = json.dumps({
        "structure": [
            {"type": "paragraph", "text": "Third", "position": 10},
            {"type": "heading", "level": 1, "text": "First", "position": 0},
            {"type": "paragraph", "text": "Second", "position": 5}
        ],
        "metadata": {
            "total_elements": 3,
            "word_count": 50,
            "has_structure": True
        }
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    state = {
        "messages": [HumanMessage(content="ignored")],
        "context": {"task": "doc_structure", "text": "Document text"},
        "doc_structure_request": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_structure_node(state))

    assert result.get("error") is None
    payload = json.loads(result["response"])
    # Elements should be sorted and positions recalculated to 0, 1, 2
    assert payload["structure"][0]["text"] == "First"
    assert payload["structure"][0]["position"] == 0
    assert payload["structure"][1]["text"] == "Second"
    assert payload["structure"][1]["position"] == 1
    assert payload["structure"][2]["text"] == "Third"
    assert payload["structure"][2]["position"] == 2


def test_doc_structure_node_validates_heading_levels(monkeypatch):
    """Test that heading levels are validated (must be 1-3)."""
    captured = {}
    fake_json = json.dumps({
        "structure": [
            {"type": "heading", "level": 1, "text": "H1 Valid", "position": 0},
            {"type": "heading", "level": 0, "text": "H0 Invalid", "position": 1},  # level < 1
            {"type": "heading", "level": 2, "text": "H2 Valid", "position": 2},
            {"type": "heading", "level": 4, "text": "H4 Invalid", "position": 3},  # level > 3
            {"type": "heading", "level": 3, "text": "H3 Valid", "position": 4}
        ],
        "metadata": {
            "total_elements": 5,
            "word_count": 50,
            "has_structure": True
        }
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    state = {
        "messages": [HumanMessage(content="ignored")],
        "context": {"task": "doc_structure", "text": "Document text"},
        "doc_structure_request": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_structure_node(state))

    assert result.get("error") is None
    payload = json.loads(result["response"])
    # Only headings with level 1-3 should remain
    assert len(payload["structure"]) == 3
    assert all(1 <= elem["level"] <= 3 for elem in payload["structure"])


def test_doc_structure_node_validates_list_type(monkeypatch):
    """Test that list_type is validated (bullet or numbered)."""
    captured = {}
    fake_json = json.dumps({
        "structure": [
            {"type": "list", "list_type": "bullet", "items": ["Item 1", "Item 2"], "position": 0},
            {"type": "list", "list_type": "invalid", "items": ["Item 3"], "position": 1},  # invalid type
            {"type": "list", "list_type": "numbered", "items": ["Item 4"], "position": 2}
        ],
        "metadata": {
            "total_elements": 3,
            "word_count": 50,
            "has_structure": True
        }
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    state = {
        "messages": [HumanMessage(content="ignored")],
        "context": {"task": "doc_structure", "text": "Document text"},
        "doc_structure_request": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_structure_node(state))

    assert result.get("error") is None
    payload = json.loads(result["response"])
    assert len(payload["structure"]) == 3
    # Invalid list_type should be converted to "bullet"
    assert payload["structure"][1]["list_type"] == "bullet"
    assert payload["structure"][0]["list_type"] == "bullet"
    assert payload["structure"][2]["list_type"] == "numbered"


def test_doc_structure_node_filters_empty_list_items(monkeypatch):
    """Test that empty list items are filtered out."""
    captured = {}
    fake_json = json.dumps({
        "structure": [
            {"type": "list", "list_type": "bullet", "items": ["Valid item", "", "  ", "Another valid"], "position": 0}
        ],
        "metadata": {
            "total_elements": 1,
            "word_count": 50,
            "has_structure": True
        }
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    state = {
        "messages": [HumanMessage(content="ignored")],
        "context": {"task": "doc_structure", "text": "Document text"},
        "doc_structure_request": {},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_structure_node(state))

    assert result.get("error") is None
    payload = json.loads(result["response"])
    # Only non-empty items should remain
    assert len(payload["structure"][0]["items"]) == 2
    assert "Valid item" in payload["structure"][0]["items"]
    assert "Another valid" in payload["structure"][0]["items"]


def test_doc_structure_node_prefers_context_text_without_task(monkeypatch):
    """Test that context.text is preferred even without task=doc_structure."""
    captured = {}
    fake_json = json.dumps({
        "structure": [
            {"type": "heading", "level": 1, "text": "Document Title", "position": 0}
        ],
        "metadata": {
            "total_elements": 1,
            "word_count": 20,
            "has_structure": True
        }
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))

    message_text = "Analyse this document structure."
    doc_text = "# Document Title\nThis is the actual document content to analyze."

    state = {
        "messages": [HumanMessage(content=message_text)],
        "context": {"text": doc_text},
        "doc_structure_request": {"text": message_text, "mode": "fast", "language": "en"},
        "config": {"llm": {"provider": "ollama", "model": "llama3.1:8b", "base_url": "http://127.0.0.1:11434"}},
    }

    result = asyncio.run(doc_structure_node(state))

    assert result.get("error") is None
    assert result["doc_structure_request"]["text"] == doc_text
    assert doc_text in captured["prompt"]
    assert message_text not in captured["prompt"]
