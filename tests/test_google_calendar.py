import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from langchain_core.messages import HumanMessage

# ---------------------------------------------------------------------------
# Mock Google API
# ---------------------------------------------------------------------------
def _mock_calendar_service(events=None):
    """Create a mock Google Calendar service."""
    mock_service = MagicMock()
    mock_events = MagicMock()

    # Mock list
    mock_events.list.return_value.execute.return_value = {
        "items": events or []
    }

    # Mock insert
    mock_events.insert.return_value.execute.return_value = {
        "summary": "Test Event",
        "htmlLink": "https://calendar.google.com/event/123"
    }

    # Mock delete
    mock_events.delete.return_value.execute.return_value = None

    mock_service.events.return_value = mock_events
    return mock_service


# ---------------------------------------------------------------------------
# Handler Tests
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_calendar_list_returns_events():
    """calendar_list_events returns formatted event list."""
    from app.services.mcp.google_calendar import calendar_list_events

    mock_events = [
        {
            "summary": "Team Meeting",
            "start": {"dateTime": "2026-02-10T14:00:00"},
            "end": {"dateTime": "2026-02-10T15:00:00"},
            "location": "Room A",
            "description": "Weekly sync"
        }
    ]

    with patch("app.services.mcp.google_calendar._get_calendar_service",
               return_value=_mock_calendar_service(mock_events)):
        result = await calendar_list_events(max_results=5)

    assert "Team Meeting" in result
    assert "Room A" in result


@pytest.mark.asyncio
async def test_calendar_list_empty():
    """calendar_list_events handles no events."""
    from app.services.mcp.google_calendar import calendar_list_events

    with patch("app.services.mcp.google_calendar._get_calendar_service",
               return_value=_mock_calendar_service([])):
        result = await calendar_list_events()

    assert "Aucun événement" in result


@pytest.mark.asyncio
async def test_calendar_create_success():
    """calendar_create_event creates and returns confirmation."""
    from app.services.mcp.google_calendar import calendar_create_event

    with patch("app.services.mcp.google_calendar._get_calendar_service",
               return_value=_mock_calendar_service()):
        result = await calendar_create_event(
            summary="Test Event",
            start_time="2026-02-15 14:00"
        )

    assert "Événement créé" in result
    assert "calendar.google.com" in result


@pytest.mark.asyncio
async def test_calendar_search_finds_events():
    """calendar_search_events returns matching events."""
    from app.services.mcp.google_calendar import calendar_search_events

    mock_events = [{"summary": "Meeting with Pierre", "start": {"date": "2026-02-12"}}]

    with patch("app.services.mcp.google_calendar._get_calendar_service",
               return_value=_mock_calendar_service(mock_events)):
        result = await calendar_search_events("Pierre")

    assert "Pierre" in result


# ---------------------------------------------------------------------------
# Date Parsing Tests
# ---------------------------------------------------------------------------
def test_parse_datetime_relative():
    """_parse_datetime handles 'demain', 'dans 3 jours'."""
    from app.services.mcp.google_calendar import _parse_datetime
    import datetime

    result = _parse_datetime("demain")
    tomorrow = datetime.datetime.now() + datetime.timedelta(days=1)
    assert result.date() == tomorrow.date()

    result = _parse_datetime("dans 3 jours")
    expected = datetime.datetime.now() + datetime.timedelta(days=3)
    assert result.date() == expected.date()


def test_parse_datetime_iso():
    """_parse_datetime handles ISO format."""
    from app.services.mcp.google_calendar import _parse_datetime

    result = _parse_datetime("2026-03-15T14:30:00")
    assert result.year == 2026
    assert result.month == 3
    assert result.hour == 14


# ---------------------------------------------------------------------------
# Decision Node Tests (with calendar)
# ---------------------------------------------------------------------------
_LLM_STATE = {
    "context": {"llm": {"provider": "google", "model": "gemini-2.5-flash"}},
    "config": {"llm": {"provider": "google", "model": "gemini-2.5-flash"}},
    "error": None
}

def _mock_llm_response(json_text: str):
    """Create a mock LLM that returns the given JSON."""
    from langchain_core.messages import AIMessage
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content=json_text))
    return patch("app.nodes.decision.get_llm_with_fallback", return_value=mock_llm)


@pytest.mark.asyncio
async def test_decision_routes_calendar_list():
    """LLM routes 'montre mon agenda' to calendar_list."""
    from app.nodes.decision import decision_node

    with _mock_llm_response('{"tool": "calendar_list", "max_results": 5}'):
        state = {**_LLM_STATE, "messages": [HumanMessage(content="montre mon agenda de demain")]}
        result = await decision_node(state)

    assert result["needs_mcp_tools"] is True
    assert result["mcp_tools_needed"][0]["name"] == "calendar_list"


@pytest.mark.asyncio
async def test_decision_routes_calendar_create():
    """LLM routes 'ajoute une réunion' to calendar_create."""
    from app.nodes.decision import decision_node

    with _mock_llm_response('{"tool": "calendar_create", "summary": "Team meeting", "start_time": "2026-02-15 14:00"}'):
        state = {**_LLM_STATE, "messages": [HumanMessage(content="ajoute une réunion demain à 14h")]}
        result = await decision_node(state)

    assert result["needs_mcp_tools"] is True
    assert result["mcp_tools_needed"][0]["name"] == "calendar_create"


@pytest.mark.asyncio
async def test_decision_routes_multi_tools():
    """LLM routes to multiple tools when chaining is needed."""
    from app.nodes.decision import decision_node

    multi_tool_response = '''{"tools": [
        {"tool": "web_search", "query": "conférences AI mars 2026"},
        {"tool": "calendar_create", "summary": "Conférence AI", "start_time": "2026-03-15", "depends_on": "web_search"}
    ]}'''

    with _mock_llm_response(multi_tool_response):
        state = {**_LLM_STATE, "messages": [HumanMessage(content="cherche les conférences AI en mars et ajoute-les à mon agenda")]}
        result = await decision_node(state)

    assert result["needs_mcp_tools"] is True
    assert len(result["mcp_tools_needed"]) == 2
    assert result["mcp_tools_needed"][0]["name"] == "web_search"
    assert result["mcp_tools_needed"][1]["name"] == "calendar_create"
    assert result["mcp_tools_needed"][1]["depends_on"] == "web_search"


# ---------------------------------------------------------------------------
# MCP Registration Tests
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_mcp_server_has_calendar_tools():
    """All 4 calendar tools are registered on MCPServer."""
    from app.services.mcp.server import get_mcp_server
    from app.services.mcp.google_calendar import setup_google_calendar

    setup_google_calendar()
    server = get_mcp_server()
    registered = server.tool_registry.get_all_tools()

    assert "calendar_list" in registered
    assert "calendar_create" in registered
    assert "calendar_delete" in registered
    assert "calendar_search" in registered