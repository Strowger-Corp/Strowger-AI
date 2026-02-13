import asyncio
import json

from langchain_core.messages import AIMessage, HumanMessage

from app.nodes.email_classify import email_classify_node
from app.utils import llm_factory
from app.services.mcp import tools as mcp_tools


class _FakeLLM:
    """Fake LLM that tracks calls and captures the prompt."""

    def __init__(self, response_content: str, captured: dict):
        self._response_content = response_content
        self._captured = captured

    async def ainvoke(self, messages):
        self._captured["called"] = True
        self._captured["prompt"] = messages[-1].content
        return AIMessage(content=self._response_content)


def _stub_mcp(monkeypatch, preferences=None):
    """Patch MCP fetch_preferences with a simple stub."""
    monkeypatch.setattr(mcp_tools, "fetch_preferences", lambda uid: preferences or [])


# ---------------------------------------------------------------------------
# Test 1: High importance email
# ---------------------------------------------------------------------------

def test_email_classify_node_high_importance(monkeypatch):
    """Urgent email from CEO is classified as high importance."""
    captured = {}
    fake_json = json.dumps({
        "importance": "high",
        "score": 0.95,
        "reasoning": "Urgent request from CEO with deadline",
        "category": "urgent",
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))
    _stub_mcp(monkeypatch)

    state = {
        "messages": [HumanMessage(content="classify this email")],
        "context": {
            "task": "email_classify",
            "subject": "URGENT: Budget Review Needed",
            "body": "Please review the Q4 budget by end of day. This is critical.",
            "sender": "ceo@company.com",
            "recipients": ["me@company.com", "cfo@company.com"],
        },
        "email_classify_request": {},
        "config": {"llm": {"provider": "bedrock", "model": "claude-3.5-sonnet"}},
    }

    result = asyncio.run(email_classify_node(state))

    assert result.get("error") is None
    assert captured.get("called") is True
    parsed = json.loads(result["response"])
    assert parsed["importance"] == "high"
    assert parsed["score"] > 0.7
    assert parsed["category"] == "urgent"
    assert "URGENT" in captured["prompt"]
    assert "ceo@company.com" in captured["prompt"]


# ---------------------------------------------------------------------------
# Test 2: Low importance email (newsletter)
# ---------------------------------------------------------------------------

def test_email_classify_node_low_importance(monkeypatch):
    """Newsletter is classified as low importance."""
    captured = {}
    fake_json = json.dumps({
        "importance": "low",
        "score": 0.15,
        "reasoning": "Automated newsletter, no action required",
        "category": "newsletter",
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))
    _stub_mcp(monkeypatch)

    state = {
        "messages": [HumanMessage(content="classify this email")],
        "context": {
            "task": "email_classify",
            "subject": "Weekly Newsletter - Tech Trends",
            "body": "Here are this week's top tech stories...",
            "sender": "newsletter@techsite.com",
        },
        "email_classify_request": {},
        "config": {"llm": {"provider": "bedrock", "model": "claude-3.5-sonnet"}},
    }

    result = asyncio.run(email_classify_node(state))

    assert result.get("error") is None
    parsed = json.loads(result["response"])
    assert parsed["importance"] == "low"
    assert parsed["category"] == "newsletter"


# ---------------------------------------------------------------------------
# Test 3: With user preferences
# ---------------------------------------------------------------------------

def test_email_classify_node_with_preferences(monkeypatch):
    """User preferences are included in the LLM prompt."""
    captured = {}
    fake_json = json.dumps({
        "importance": "high",
        "score": 0.85,
        "reasoning": "Meeting related, user prioritizes meetings",
        "category": "meeting",
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))
    _stub_mcp(monkeypatch, preferences=[
        {"key": "priority_senders", "value": "boss@company.com"},
        {"key": "priority_topics", "value": "meetings"},
    ])

    state = {
        "messages": [HumanMessage(content="classify this email")],
        "context": {
            "task": "email_classify",
            "subject": "Team Standup Tomorrow",
            "body": "Reminder: daily standup at 9am",
            "sender": "boss@company.com",
            "user_id": "user1",
        },
        "email_classify_request": {},
        "config": {"llm": {"provider": "bedrock", "model": "claude-3.5-sonnet"}},
    }

    result = asyncio.run(email_classify_node(state))

    assert result.get("error") is None
    assert captured.get("called") is True
    assert "priority_senders" in captured["prompt"]
    assert "boss@company.com" in captured["prompt"]


# ---------------------------------------------------------------------------
# Test 4: Empty input returns error
# ---------------------------------------------------------------------------

def test_email_classify_node_empty_input():
    """Returns error when subject and body are both empty."""
    state = {
        "messages": [HumanMessage(content="")],
        "context": {
            "task": "email_classify",
            "subject": "",
            "body": "",
        },
        "email_classify_request": {},
        "config": {"llm": {"provider": "bedrock", "model": "claude-3.5-sonnet"}},
    }

    result = asyncio.run(email_classify_node(state))

    assert result.get("error") == "Email classification requires non-empty subject or body"
    assert result.get("email_classify_request") is not None


# ---------------------------------------------------------------------------
# Test 5: LLM failure fallback
# ---------------------------------------------------------------------------

def test_email_classify_node_llm_failure_fallback(monkeypatch):
    """When LLM fails, returns fallback medium importance (not an error)."""
    captured = {}

    class _FailingLLM:
        async def ainvoke(self, messages):
            captured["called"] = True
            raise RuntimeError("LLM unavailable")

    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FailingLLM())
    _stub_mcp(monkeypatch)

    state = {
        "messages": [HumanMessage(content="classify this")],
        "context": {
            "task": "email_classify",
            "subject": "Some email",
            "body": "Some content here",
        },
        "email_classify_request": {},
        "config": {"llm": {"provider": "bedrock", "model": "claude-3.5-sonnet"}},
    }

    result = asyncio.run(email_classify_node(state))

    assert captured.get("called") is True
    # Fallback: no error, returns medium importance
    assert result.get("error") is None
    parsed = json.loads(result["response"])
    assert parsed["importance"] == "medium"
    assert parsed["score"] == 0.5
    assert parsed["category"] == "other"


# ---------------------------------------------------------------------------
# Test 6: Subject-only email (no body) still works
# ---------------------------------------------------------------------------

def test_email_classify_node_subject_only(monkeypatch):
    """Email with subject but no body is classified correctly."""
    captured = {}
    fake_json = json.dumps({
        "importance": "medium",
        "score": 0.5,
        "reasoning": "Subject-only email",
        "category": "informational",
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))
    _stub_mcp(monkeypatch)

    state = {
        "messages": [HumanMessage(content="classify this email")],
        "context": {
            "task": "email_classify",
            "subject": "FYI: Server migration complete",
            "body": "",
        },
        "email_classify_request": {},
        "config": {"llm": {"provider": "bedrock", "model": "claude-3.5-sonnet"}},
    }

    result = asyncio.run(email_classify_node(state))

    assert result.get("error") is None
    parsed = json.loads(result["response"])
    assert parsed["importance"] == "medium"


# ---------------------------------------------------------------------------
# Test 7: Result JSON schema is valid
# ---------------------------------------------------------------------------

def test_email_classify_node_valid_json_schema(monkeypatch):
    """Result response contains the expected JSON schema keys."""
    captured = {}
    fake_json = json.dumps({
        "importance": "high",
        "score": 0.88,
        "reasoning": "Action required",
        "category": "action_required",
    })
    monkeypatch.setattr(llm_factory, "get_llm", lambda _: _FakeLLM(fake_json, captured))
    _stub_mcp(monkeypatch)

    state = {
        "messages": [HumanMessage(content="classify")],
        "context": {
            "task": "email_classify",
            "subject": "Action Required: Review PR",
            "body": "Please review the pull request before EOD",
        },
        "email_classify_request": {},
        "config": {"llm": {"provider": "bedrock", "model": "claude-3.5-sonnet"}},
    }

    result = asyncio.run(email_classify_node(state))

    assert result.get("error") is None
    payload = json.loads(result["response"])
    assert set(payload.keys()) == {"importance", "score", "reasoning", "category"}
    assert payload["importance"] in ("high", "medium", "low")
    assert 0.0 <= payload["score"] <= 1.0
    assert isinstance(payload["reasoning"], str)
    assert payload["category"] in (
        "urgent", "action_required", "meeting", "informational",
        "newsletter", "automated", "personal", "other",
    )
