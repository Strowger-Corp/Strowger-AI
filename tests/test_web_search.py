"""
Tests for [MCP] Web Search POC -- issue #12.

Covers:
  - All 4 search-type handlers (text, images, news, videos)
  - Error handling (exception, empty results)
  - Content extraction (_fetch_page_content, _enrich_results)
  - Decision node: LLM routing (mocked) + keyword fallback
  - Edge cases (error propagation, weather placeholder)
  - MCP Server registration + execute path

Run with:
  pytest tests/ -v
"""
import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, ToolMessage


# ---------------------------------------------------------------------------
# Helper: build a fake DDGS context manager mock
# ---------------------------------------------------------------------------
def _mock_ddgs(method: str, return_value):
    """Patch DDGS so that ddgs.<method>() returns the given value."""
    mock_instance = MagicMock()
    setattr(mock_instance, method, MagicMock(return_value=return_value))
    mock_instance.__enter__ = MagicMock(return_value=mock_instance)
    mock_instance.__exit__ = MagicMock(return_value=False)

    patcher = patch("app.services.mcp.web_search.DDGS", return_value=mock_instance)
    return patcher


def _mock_llm_response(json_text: str):
    """Patch get_llm_with_fallback so that ainvoke returns an AIMessage with json_text."""
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content=json_text))
    return patch("app.nodes.decision.get_llm_with_fallback", return_value=mock_llm)


# ---------------------------------------------------------------------------
# Fixture data
# ---------------------------------------------------------------------------
TEXT_RESULTS = [
    {"title": "Python Tutorial", "body": "Learn Python basics.", "href": "https://example.com/python"},
    {"title": "Advanced Python", "body": "Deep dive.", "href": "https://example.com/advanced"},
]

IMAGE_RESULTS = [
    {"title": "Cat Photo", "src": "https://img.example.com/cat.jpg", "href": "https://example.com/cats"},
    {"title": "Dog Photo", "src": "https://img.example.com/dog.jpg", "href": "https://example.com/dogs"},
]

NEWS_RESULTS = [
    {"title": "AI News Today", "body": "AI is advancing.", "url": "https://news.example.com/ai", "date": "2025-01-15"},
    {"title": "Tech Update", "body": "New framework released.", "url": "https://news.example.com/tech", "date": "2025-01-14"},
]

VIDEO_RESULTS = [
    {"title": "Python Tutorial Video", "url": "https://video.example.com/py", "duration": "10:30", "content": "Learn Python step by step."},
    {"title": "AI Explained", "url": "https://video.example.com/ai", "duration": "5:20", "content": "What is AI?"},
]

# Base state carrying llm config for decision-node tests.
# "config" has NO api_key so _route_with_llm (teammate's router) fails fast
# and falls through to _route_web_calendar (our router, which gets mocked).
_LLM_STATE = {
    "context": {"llm": {"provider": "google", "model": "gemini-2.5-flash"}},
    "config": {"llm": {"provider": "google", "model": "gemini-2.5-flash"}},
    "error": None
}


# ===========================================================================
# 1. Handler tests -- each search type
# ===========================================================================

@pytest.mark.asyncio
async def test_web_search_returns_formatted_text():
    with _mock_ddgs("text", TEXT_RESULTS), \
         patch("app.services.mcp.web_search._enrich_results", new=AsyncMock(return_value=TEXT_RESULTS)):
        from app.services.mcp.web_search import web_search
        result = await web_search("python tutorials")

    assert "1. Python Tutorial" in result
    assert "https://example.com/python" in result
    assert "2. Advanced Python" in result


@pytest.mark.asyncio
async def test_image_search_returns_formatted_images():
    with _mock_ddgs("images", IMAGE_RESULTS):
        from app.services.mcp.web_search import image_search
        result = await image_search("cats")

    assert "Cat Photo" in result
    assert "https://img.example.com/cat.jpg" in result
    assert "Image:" in result


@pytest.mark.asyncio
async def test_news_search_returns_formatted_news():
    with _mock_ddgs("news", NEWS_RESULTS):
        from app.services.mcp.web_search import news_search
        result = await news_search("AI")

    assert "AI News Today" in result
    assert "2025-01-15" in result
    assert "Date:" in result


@pytest.mark.asyncio
async def test_video_search_returns_formatted_videos():
    with _mock_ddgs("videos", VIDEO_RESULTS):
        from app.services.mcp.web_search import video_search
        result = await video_search("python")

    assert "Python Tutorial Video" in result
    assert "10:30" in result
    assert "Duration:" in result


# ===========================================================================
# 2. Error handling tests
# ===========================================================================

@pytest.mark.asyncio
async def test_search_handles_exception():
    """If DuckDuckGo throws, return a user-friendly error string, not a crash."""
    mock_instance = MagicMock()
    mock_instance.text.side_effect = Exception("Connection timeout")
    mock_instance.__enter__ = MagicMock(return_value=mock_instance)
    mock_instance.__exit__ = MagicMock(return_value=False)

    with patch("app.services.mcp.web_search.DDGS", return_value=mock_instance):
        from app.services.mcp.web_search import web_search
        result = await web_search("test")

    assert "Search failed" in result
    assert "Connection timeout" in result


@pytest.mark.asyncio
async def test_search_empty_results():
    """If DuckDuckGo returns [], return 'No results' message."""
    with _mock_ddgs("text", []):
        from app.services.mcp.web_search import web_search
        result = await web_search("xyznonexistent999")

    assert "No" in result
    assert "results" in result


# ===========================================================================
# 3. Content extraction tests
# ===========================================================================

@pytest.mark.asyncio
async def test_fetch_page_content_success():
    """_fetch_page_content returns extracted text on 200, strips scripts."""
    from app.services.mcp.web_search import _fetch_page_content

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.text = "<html><body><p>Hello world content is a great introduction to programming and covers many useful topics for beginners who want to learn.</p><script>evil()</script></body></html>"

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with patch("app.services.mcp.web_search.httpx.AsyncClient", return_value=mock_client):
        result = await _fetch_page_content("https://example.com", "hello world")

    assert result is not None
    assert "Hello world content" in result
    assert "programming" in result
    assert "evil()" not in result


@pytest.mark.asyncio
async def test_fetch_page_content_404():
    """_fetch_page_content returns None on non-200 status."""
    from app.services.mcp.web_search import _fetch_page_content

    mock_response = MagicMock()
    mock_response.status_code = 404

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with patch("app.services.mcp.web_search.httpx.AsyncClient", return_value=mock_client):
        result = await _fetch_page_content("https://example.com/missing", "test query")

    assert result is None


@pytest.mark.asyncio
async def test_fetch_page_content_exception():
    """_fetch_page_content returns None when the HTTP request raises."""
    from app.services.mcp.web_search import _fetch_page_content

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(side_effect=Exception("timeout"))
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with patch("app.services.mcp.web_search.httpx.AsyncClient", return_value=mock_client):
        result = await _fetch_page_content("https://example.com/slow", "test query")

    assert result is None


@pytest.mark.asyncio
async def test_enrich_results_replaces_body():
    """_enrich_results replaces body with fetched content for top results."""
    from app.services.mcp.web_search import _enrich_results

    fetched = ["Full page content from URL 1", "Full page content from URL 2"]
    with patch("app.services.mcp.web_search._fetch_page_content", new=AsyncMock(side_effect=fetched)), \
         patch("app.services.mcp.web_search._score_relevance", new=AsyncMock(return_value=8.0)):
        result = await _enrich_results(TEXT_RESULTS, "python tutorials")

    assert result[0]["body"] == "Full page content from URL 1"
    assert result[1]["body"] == "Full page content from URL 2"


@pytest.mark.asyncio
async def test_enrich_results_fallback_on_none():
    """_enrich_results keeps original snippet when fetch returns None."""
    from app.services.mcp.web_search import _enrich_results

    fetched = [None, "Fetched content"]
    with patch("app.services.mcp.web_search._fetch_page_content", new=AsyncMock(side_effect=fetched)), \
         patch("app.services.mcp.web_search._score_relevance", new=AsyncMock(return_value=8.0)):
        result = await _enrich_results(TEXT_RESULTS, "python tutorials")

    # First result keeps the original DDG snippet
    assert result[0]["body"] == "Learn Python basics."
    # Second result is enriched
    assert result[1]["body"] == "Fetched content"


@pytest.mark.asyncio
async def test_fetch_page_content_filters_noise():
    """Noise elements (forms, login divs, cookie banners, JSON-LD scripts) are
    stripped and short irrelevant fragments are removed by _filter_relevant."""
    from app.services.mcp.web_search import _fetch_page_content

    noisy_html = """
    <html><body>
      <script type="application/ld+json">{"@context":"https://schema.org","@type":"Article"}</script>
      <div class="login-modal">
        <input type="text" placeholder="Nom d'utilisateur" />
        <button>Se connecter</button>
      </div>
      <form>
        <input type="text" name="email" />
        <button>S'inscrire</button>
      </form>
      <div id="cookie-banner">J'accepte la politique de confidentialité</div>
      <nav>Accueil | À propos | Contact</nav>
      <article>
        <p>Python est un langage de programmation très populaire. Il est utilisé pour le développement web, la science des données et l'intelligence artificielle.</p>
        <p>Les tutoriels Python vous permettent d'apprendre rapidement les bases du langage et de créer vos premiers programmes en Python.</p>
      </article>
    </body></html>
    """

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.text = noisy_html

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with patch("app.services.mcp.web_search.httpx.AsyncClient", return_value=mock_client):
        result = await _fetch_page_content("https://example.com/python", "tutoriels python")

    assert result is not None
    # Real content survives
    assert "langage de programmation" in result
    assert "tutoriels Python" in result
    # Noise is gone
    assert "schema.org" not in result
    assert "Se connecter" not in result
    assert "S'inscrire" not in result
    assert "cookie" not in result.lower()
    assert "Accueil" not in result


# ===========================================================================
# 4. Decision node -- LLM routing
# ===========================================================================

@pytest.mark.asyncio
async def test_decision_llm_routes_web_search():
    """LLM decides web_search -> tool is called with the extracted query."""
    from app.nodes.decision import decision_node

    state = {**_LLM_STATE, "messages": [HumanMessage(content="What is the latest news on AI?")]}
    with _mock_llm_response('{"tool": "web_search", "query": "latest news on AI"}'):
        result = await decision_node(state)

    assert result["needs_mcp_tools"] is True
    assert result["mcp_tools_needed"][0]["name"] == "web_search"
    assert "latest news on AI" in result["mcp_tools_needed"][0]["arguments"]["query"]


@pytest.mark.asyncio
async def test_decision_llm_routes_no_tool():
    """LLM decides no tool needed -> goes straight to response."""
    from app.nodes.decision import decision_node

    state = {**_LLM_STATE, "messages": [HumanMessage(content="hello how are you")]}
    with _mock_llm_response('{"tool": "none"}'):
        result = await decision_node(state)

    assert result["needs_mcp_tools"] is False


@pytest.mark.asyncio
async def test_decision_llm_routes_web_search_french():
    """LLM correctly routes a French query to web_search."""
    from app.nodes.decision import decision_node

    state = {**_LLM_STATE, "messages": [HumanMessage(content="recherche les tutoriels python")]}
    with _mock_llm_response('{"tool": "web_search", "query": "les tutoriels python"}'):
        result = await decision_node(state)

    assert result["needs_mcp_tools"] is True
    assert result["mcp_tools_needed"][0]["name"] == "web_search"
    assert "tutoriels python" in result["mcp_tools_needed"][0]["arguments"]["query"]


@pytest.mark.asyncio
async def test_decision_llm_fails_keyword_fallback():
    """LLM throws -> keyword fallback catches 'search' keyword."""
    from app.nodes.decision import decision_node

    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(side_effect=Exception("API error"))

    state = {**_LLM_STATE, "messages": [HumanMessage(content="search for python tutorials")]}
    with patch("app.nodes.decision.get_llm_with_fallback", return_value=mock_llm):
        result = await decision_node(state)

    assert result["needs_mcp_tools"] is True
    assert result["mcp_tools_needed"][0]["name"] == "web_search"
    assert "python tutorials" in result["mcp_tools_needed"][0]["arguments"]["query"]


@pytest.mark.asyncio
async def test_decision_llm_fails_no_keyword():
    """LLM throws and no keyword matches -> no tool, go to response."""
    from app.nodes.decision import decision_node

    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(side_effect=Exception("API error"))

    state = {**_LLM_STATE, "messages": [HumanMessage(content="hello how are you")]}
    with patch("app.nodes.decision.get_llm_with_fallback", return_value=mock_llm):
        result = await decision_node(state)

    assert result["needs_mcp_tools"] is False


@pytest.mark.asyncio
async def test_decision_llm_invalid_json_keyword_fallback():
    """LLM returns garbage (not valid JSON) -> keyword fallback kicks in."""
    from app.nodes.decision import decision_node

    state = {**_LLM_STATE, "messages": [HumanMessage(content="find information about python")]}
    with _mock_llm_response("sorry i cannot help"):
        result = await decision_node(state)

    # "find" is a keyword -> fallback routes to web_search
    assert result["needs_mcp_tools"] is True
    assert result["mcp_tools_needed"][0]["name"] == "web_search"


@pytest.mark.asyncio
async def test_decision_llm_markdown_fences_stripped():
    """LLM wraps JSON in ```json ... ``` -> fences are stripped before parsing."""
    from app.nodes.decision import decision_node

    state = {**_LLM_STATE, "messages": [HumanMessage(content="what is python?")]}
    with _mock_llm_response('```json\n{"tool": "web_search", "query": "what is python"}\n```'):
        result = await decision_node(state)

    assert result["needs_mcp_tools"] is True
    assert result["mcp_tools_needed"][0]["name"] == "web_search"
    assert "what is python" in result["mcp_tools_needed"][0]["arguments"]["query"]


# ===========================================================================
# 5. Edge cases
# ===========================================================================

@pytest.mark.asyncio
async def test_decision_error_state_propagates():
    """If error is already in state, return it immediately (no LLM call)."""
    from app.nodes.decision import decision_node

    state = {"messages": [HumanMessage(content="search something")], "error": "previous error"}
    result = await decision_node(state)

    assert result["error"] == "previous error"


# ===========================================================================
# 6. MCP Server registration -- tools live on MCPServer, not module-level
# ===========================================================================

@pytest.mark.asyncio
async def test_mcp_server_has_all_search_tools_registered():
    """All 4 search tools must be registered on MCPServer's tool_registry,
    not on the old module-level _tool_registry.  This is what makes them
    reachable via the MCP protocol (list_tools / call_tool handlers)."""
    from app.services.mcp.server import get_mcp_server
    from app.services.mcp.web_search import setup_web_search

    setup_web_search()          # idempotent -- safe to call again
    server = get_mcp_server()
    registered = server.tool_registry.get_all_tools()

    assert "web_search"   in registered
    assert "image_search" in registered
    assert "news_search"  in registered
    assert "video_search" in registered


@pytest.mark.asyncio
async def test_mcp_server_execute_routes_to_handler():
    """MCPServer.execute() must route through its own registry and
    actually call the handler (with a mocked DDGS + mocked enrichment)."""
    from app.services.mcp.server import get_mcp_server
    from app.services.mcp.web_search import setup_web_search

    setup_web_search()
    server = get_mcp_server()

    with _mock_ddgs("text", TEXT_RESULTS), \
         patch("app.services.mcp.web_search._enrich_results", new=AsyncMock(return_value=TEXT_RESULTS)):
        result = await server.execute("web_search", {"query": "python tutorials"})

    assert "Python Tutorial" in result
    assert "https://example.com/python" in result


# ===========================================================================
# 7. Response node -- search-result injection into SystemMessage
# ===========================================================================

def test_prepare_messages_injects_tool_results():
    """ToolMessage content is moved into the SystemMessage so Gemini sees it."""
    from app.nodes.response import _prepare_messages_with_tool_results

    msgs = [
        HumanMessage(content="météo Lyon?"),
        ToolMessage(content="1. Lyon weather: 8°C, rain expected.", tool_call_id="web_search_1"),
    ]
    prepared = _prepare_messages_with_tool_results(msgs)

    # First message must be SystemMessage
    assert isinstance(prepared[0], SystemMessage)
    # Search results are inside the system message
    assert "8°C" in prepared[0].content
    assert "tool results" in prepared[0].content.lower()
    # Today's date is present
    import datetime
    assert datetime.date.today().isoformat() in prepared[0].content
    # ToolMessage is stripped; only HumanMessage remains after system
    assert len(prepared) == 2
    assert isinstance(prepared[1], HumanMessage)


def test_prepare_messages_no_tool_results():
    """Without ToolMessage, SystemMessage still has today's date but no results section."""
    from app.nodes.response import _prepare_messages_with_tool_results

    msgs = [HumanMessage(content="bonjour")]
    prepared = _prepare_messages_with_tool_results(msgs)

    assert isinstance(prepared[0], SystemMessage)
    import datetime
    assert datetime.date.today().isoformat() in prepared[0].content
    # No "search results" section
    assert "tool results" not in prepared[0].content.lower()
    # Original message preserved
    assert len(prepared) == 2
    assert prepared[1].content == "bonjour"
