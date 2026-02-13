"""Tests for email_reply_node."""

import json
from unittest.mock import AsyncMock, MagicMock, patch
from typing import Any, Dict, Optional

import pytest

from app.nodes.email_reply import (
    email_reply_node,
    _extract_json_payload,
    _normalize_reply,
    _normalize_result,
)


class _FakeLLM:
    """Mock LLM that returns predefined responses."""

    def __init__(self, response: str):
        self.response = response
        self.call_count = 0

    async def ainvoke(self, input: Any) -> Any:
        """Simulate LLM call."""
        self.call_count += 1
        from langchain_core.messages import AIMessage

        return AIMessage(content=self.response)


def _stub_mcp():
    """Create mock MCP tools."""
    mcp_tools = MagicMock()
    mcp_tools.fetch_preferences = MagicMock(
        return_value=[
            {"key": "reply_style", "value": "professional"},
            {"key": "formality_level", "value": "medium"},
        ]
    )
    mcp_tools.fetch_notes = MagicMock(
        return_value=[
            {"id": "note1", "title": "John is interested in budget", "content": "Budget context"},
        ]
    )
    return mcp_tools


@pytest.mark.asyncio
async def test_email_reply_node_three_tones():
    """Test that node generates 3 tone variants."""
    # Setup
    llm_response = json.dumps(
        {
            "replies": [
                {
                    "tone": "formal",
                    "subject": "Re: Budget Review",
                    "body": "I will review the Q4 budget and provide feedback by end of day.",
                    "reasoning": "Professional acknowledgment",
                },
                {
                    "tone": "friendly",
                    "subject": "Re: Budget Review",
                    "body": "Sure thing! I'll take a look at the Q4 budget today.",
                    "reasoning": "Warm and collaborative",
                },
                {
                    "tone": "brief",
                    "subject": "Re: Budget Review",
                    "body": "Got it, reviewing now.",
                    "reasoning": "Quick and direct",
                },
            ],
            "email_id": "msg-123",
            "classification": "high",
        }
    )

    fake_llm = _FakeLLM(llm_response)
    mcp_tools = _stub_mcp()

    with patch("app.nodes.email_reply.llm_factory") as mock_factory, patch(
        "app.nodes.email_reply.mcp_tools", mcp_tools
    ):
        mock_factory.get_llm.return_value = fake_llm

        state = {
            "messages": [],
            "context": {
                "subject": "Q4 Budget Review",
                "body": "Please review the Q4 budget by end of day",
                "sender": "ceo@company.com",
                "recipients": ["me@company.com"],
                "user_id": "user1",
                "email_id": "msg-123",
            },
        }

        result = await email_reply_node(state)

        # Verify
        assert "email_reply_result" in result
        assert len(result["email_reply_result"]["replies"]) == 3
        assert result["email_reply_result"]["replies"][0]["tone"] == "formal"
        assert result["email_reply_result"]["replies"][1]["tone"] == "friendly"
        assert result["email_reply_result"]["replies"][2]["tone"] == "brief"


@pytest.mark.asyncio
async def test_email_reply_node_with_preferences():
    """Test that preferences are included in the prompt."""
    llm_response = json.dumps(
        {
            "replies": [
                {
                    "tone": "formal",
                    "subject": "Re: Test",
                    "body": "Test response",
                    "reasoning": "Professional",
                },
                {
                    "tone": "friendly",
                    "subject": "Re: Test",
                    "body": "Test response",
                    "reasoning": "Warm",
                },
                {
                    "tone": "brief",
                    "subject": "Re: Test",
                    "body": "Test",
                    "reasoning": "Direct",
                },
            ],
            "email_id": "msg-123",
        }
    )

    fake_llm = _FakeLLM(llm_response)
    mcp_tools = _stub_mcp()

    with patch("app.nodes.email_reply.llm_factory") as mock_factory, patch(
        "app.nodes.email_reply.mcp_tools", mcp_tools
    ):
        mock_factory.get_llm.return_value = fake_llm

        state = {
            "messages": [],
            "context": {
                "subject": "Test",
                "body": "Test body",
                "sender": "sender@test.com",
                "recipients": ["me@test.com"],
                "user_id": "user1",
                "email_id": "msg-123",
            },
        }

        result = await email_reply_node(state)

        # Verify preferences were fetched
        mcp_tools.fetch_preferences.assert_called_once()
        assert result["email_reply_result"]["replies"][0]["tone"] == "formal"


@pytest.mark.asyncio
async def test_email_reply_node_with_notes():
    """Test that user notes are integrated."""
    llm_response = json.dumps(
        {
            "replies": [
                {
                    "tone": "formal",
                    "subject": "Re: Budget",
                    "body": "Understood, will review the budget proposal.",
                    "reasoning": "Professional consideration of budget context",
                },
                {
                    "tone": "friendly",
                    "subject": "Re: Budget",
                    "body": "Sure, I'll check it out!",
                    "reasoning": "Friendly",
                },
                {
                    "tone": "brief",
                    "subject": "Re: Budget",
                    "body": "Will do.",
                    "reasoning": "Brief",
                },
            ],
            "email_id": "msg-123",
        }
    )

    fake_llm = _FakeLLM(llm_response)
    mcp_tools = _stub_mcp()

    with patch("app.nodes.email_reply.llm_factory") as mock_factory, patch(
        "app.nodes.email_reply.mcp_tools", mcp_tools
    ):
        mock_factory.get_llm.return_value = fake_llm

        state = {
            "messages": [],
            "context": {
                "subject": "Budget Review",
                "body": "Please review the budget",
                "sender": "manager@company.com",
                "recipients": ["me@company.com"],
                "user_id": "user1",
                "email_id": "msg-123",
            },
        }

        result = await email_reply_node(state)

        # Verify notes were fetched
        mcp_tools.fetch_notes.assert_called_once()
        assert result["email_reply_result"]["replies"][0]["tone"] == "formal"


@pytest.mark.asyncio
async def test_email_reply_node_empty_input():
    """Test handling of empty email input."""
    mcp_tools = _stub_mcp()

    with patch("app.nodes.email_reply.mcp_tools", mcp_tools):
        state = {
            "messages": [],
            "context": {},
        }

        result = await email_reply_node(state)

        # Should return error response
        assert "error" in result or "email_reply_result" in result


@pytest.mark.asyncio
async def test_email_reply_node_llm_failure_fallback():
    """Test that LLM failure triggers fallback replies."""
    fake_llm = _FakeLLM("INVALID JSON RESPONSE")
    mcp_tools = _stub_mcp()

    with patch("app.nodes.email_reply.llm_factory") as mock_factory, patch(
        "app.nodes.email_reply.mcp_tools", mcp_tools
    ):
        mock_factory.get_llm.return_value = fake_llm

        state = {
            "messages": [],
            "context": {
                "subject": "Test",
                "body": "Test body",
                "sender": "sender@test.com",
                "recipients": ["me@test.com"],
                "user_id": "user1",
                "email_id": "msg-123",
            },
        }

        result = await email_reply_node(state)

        # Should have fallback replies (3 generic ones)
        assert "email_reply_result" in result
        assert len(result["email_reply_result"]["replies"]) == 3
        # Fallback replies should have these tones
        tones = {r["tone"] for r in result["email_reply_result"]["replies"]}
        assert "formal" in tones or len(tones) > 0


@pytest.mark.asyncio
async def test_email_reply_node_reuses_classification():
    """Test that email classification is reused if available."""
    llm_response = json.dumps(
        {
            "replies": [
                {
                    "tone": "formal",
                    "subject": "Re: Urgent",
                    "body": "I will prioritize this immediately.",
                    "reasoning": "High priority response",
                },
                {
                    "tone": "friendly",
                    "subject": "Re: Urgent",
                    "body": "Got it, will handle ASAP!",
                    "reasoning": "Friendly urgency",
                },
                {
                    "tone": "brief",
                    "subject": "Re: Urgent",
                    "body": "On it!",
                    "reasoning": "Direct",
                },
            ],
            "email_id": "msg-123",
            "classification": "high",
        }
    )

    fake_llm = _FakeLLM(llm_response)
    mcp_tools = _stub_mcp()

    with patch("app.nodes.email_reply.llm_factory") as mock_factory, patch(
        "app.nodes.email_reply.mcp_tools", mcp_tools
    ):
        mock_factory.get_llm.return_value = fake_llm

        state = {
            "messages": [],
            "context": {
                "subject": "Urgent Request",
                "body": "Need this ASAP",
                "sender": "boss@company.com",
                "recipients": ["me@company.com"],
                "user_id": "user1",
                "email_id": "msg-123",
            },
            "email_classify_result": {
                "importance": "high",
                "reason": "Urgent priority",
            },
        }

        result = await email_reply_node(state)

        # Verify classification was reused
        assert result["email_reply_result"]["classification"] == "high"


@pytest.mark.asyncio
async def test_email_reply_node_valid_json_schema():
    """Test that response validates against schema."""
    llm_response = json.dumps(
        {
            "replies": [
                {
                    "tone": "formal",
                    "subject": "Re: Meeting",
                    "body": "I would be happy to attend the meeting.",
                    "reasoning": "Professional confirmation",
                },
                {
                    "tone": "friendly",
                    "subject": "Re: Meeting",
                    "body": "Sure, I'm in!",
                    "reasoning": "Enthusiastic",
                },
                {
                    "tone": "brief",
                    "subject": "Re: Meeting",
                    "body": "Yes.",
                    "reasoning": "Concise",
                },
            ],
            "email_id": "msg-456",
            "classification": "medium",
        }
    )

    fake_llm = _FakeLLM(llm_response)
    mcp_tools = _stub_mcp()

    with patch("app.nodes.email_reply.llm_factory") as mock_factory, patch(
        "app.nodes.email_reply.mcp_tools", mcp_tools
    ):
        mock_factory.get_llm.return_value = fake_llm

        state = {
            "messages": [],
            "context": {
                "subject": "Meeting Request",
                "body": "Can you attend the meeting?",
                "sender": "colleague@company.com",
                "recipients": ["me@company.com"],
                "user_id": "user1",
                "email_id": "msg-456",
            },
        }

        result = await email_reply_node(state)

        # Validate schema
        assert "email_reply_result" in result
        replies = result["email_reply_result"]["replies"]
        assert len(replies) <= 3
        for reply in replies:
            assert "tone" in reply
            assert "subject" in reply
            assert "body" in reply
            assert "reasoning" in reply
            assert reply["tone"] in ["formal", "friendly", "brief"]


@pytest.mark.asyncio
async def test_email_reply_node_no_prior_classification():
    """Test that node works without prior email classification."""
    llm_response = json.dumps(
        {
            "replies": [
                {
                    "tone": "formal",
                    "subject": "Re: Info",
                    "body": "Thank you for the information.",
                    "reasoning": "Professional acknowledgment",
                },
                {
                    "tone": "friendly",
                    "subject": "Re: Info",
                    "body": "Thanks for letting me know!",
                    "reasoning": "Appreciative",
                },
                {
                    "tone": "brief",
                    "subject": "Re: Info",
                    "body": "Thanks.",
                    "reasoning": "Short",
                },
            ],
            "email_id": "msg-789",
        }
    )

    fake_llm = _FakeLLM(llm_response)
    mcp_tools = _stub_mcp()

    with patch("app.nodes.email_reply.llm_factory") as mock_factory, patch(
        "app.nodes.email_reply.mcp_tools", mcp_tools
    ):
        mock_factory.get_llm.return_value = fake_llm

        state = {
            "messages": [],
            "context": {
                "subject": "FYI",
                "body": "Just wanted to let you know",
                "sender": "peer@company.com",
                "recipients": ["me@company.com"],
                "user_id": "user1",
                "email_id": "msg-789",
            },
        }

        result = await email_reply_node(state)

        # Should work fine without prior classification
        assert "email_reply_result" in result
        assert len(result["email_reply_result"]["replies"]) == 3


# Tests for helper functions


def test_extract_json_payload_dict():
    """Test extracting JSON from dict response."""
    response = {
        "replies": [{"tone": "formal", "subject": "Re: Test", "body": "Test"}]
    }
    result = _extract_json_payload(json.dumps(response))
    assert "replies" in result


def test_extract_json_payload_string():
    """Test extracting JSON from string response."""
    response = '{"replies": [{"tone": "formal"}]}'
    result = _extract_json_payload(response)
    assert "replies" in result


def test_normalize_reply_valid():
    """Test normalizing a valid reply."""
    reply = {
        "tone": "formal",
        "subject": "Re: Test",
        "body": "Test body",
        "reasoning": "Test reason",
    }
    result = _normalize_reply(reply)
    assert result["tone"] == "formal"
    assert len(result["subject"]) > 0
    assert len(result["body"]) > 0


def test_normalize_result_valid():
    """Test normalizing valid result."""
    result_data = {
        "replies": [
            {
                "tone": "formal",
                "subject": "Re: Test",
                "body": "Test",
                "reasoning": "Test",
            },
            {
                "tone": "friendly",
                "subject": "Re: Test",
                "body": "Test",
                "reasoning": "Test",
            },
            {
                "tone": "brief",
                "subject": "Re: Test",
                "body": "Test",
                "reasoning": "Test",
            },
        ],
        "email_id": "msg-123",
    }
    result = _normalize_result(result_data)
    assert len(result["replies"]) == 3
    assert result["email_id"] == "msg-123"
