import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.mcp.google_calendar import (
    _calculate_priority_score,
    _format_prioritized_events,
    calendar_prioritize_handler
)


def test_priority_score_high_keywords():
    """Events with high-priority keywords get bonus points."""
    event = {"summary": "Urgent CEO Review"}
    score = _calculate_priority_score(event)
    assert score >= 30  # High-priority keyword bonus


def test_priority_score_attendees():
    """More attendees = higher score."""
    event_few = {
        "summary": "Meeting",
        "attendees": [{"email": "a@example.com"}]
    }
    event_many = {
        "summary": "Meeting",
        "attendees": [{"email": f"{i}@example.com"} for i in range(10)]
    }
    score_few = _calculate_priority_score(event_few)
    score_many = _calculate_priority_score(event_many)
    assert score_many > score_few


def test_priority_score_long_duration():
    """Meetings >1h get bonus points."""
    event = {
        "summary": "Workshop",
        "start": {"dateTime": "2026-02-10T09:00:00Z"},
        "end": {"dateTime": "2026-02-10T11:00:00Z"}  # 2 hours
    }
    score = _calculate_priority_score(event)
    assert score >= 15  # Duration bonus


def test_format_prioritized_events():
    """Format events with emoji and scores."""
    events = [
        {"summary": "High Priority", "priority_score": 95, "start": {"date": "2026-02-10"}},
        {"summary": "Low Priority", "priority_score": 20, "start": {"date": "2026-02-11"}}
    ]
    result = _format_prioritized_events(events)

    assert "🔴" in result  # High priority emoji
    assert "🟢" in result  # Low priority emoji
    assert "95/100" in result
    assert "20/100" in result
    # Should be sorted by score (high first)
    high_pos = result.find("95/100")
    low_pos = result.find("20/100")
    assert high_pos < low_pos


@pytest.mark.asyncio
@patch("app.services.mcp.google_calendar._get_calendar_service")
async def test_calendar_prioritize_handler(mock_get_service):
    """Test calendar_prioritize_handler returns prioritized events."""
    # Mock Calendar API service
    mock_service = MagicMock()
    mock_get_service.return_value = mock_service

    # Mock events().list() call
    mock_events_list = mock_service.events.return_value.list
    mock_events_list.return_value.execute.return_value = {
        "items": [
            {
                "summary": "CEO Meeting",
                "start": {"dateTime": "2026-02-10T14:00:00Z"},
                "attendees": [{"email": "ceo@example.com"}]
            },
            {
                "summary": "Coffee chat",
                "start": {"dateTime": "2026-02-10T10:00:00Z"}
            }
        ]
    }

    result = await calendar_prioritize_handler(time_min="aujourd'hui")

    assert "📊 Événements priorisés" in result
    assert "CEO Meeting" in result
    assert "/100" in result  # Score format
