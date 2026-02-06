import asyncio
import re
import httpx
from lxml import html as lxml_html
from ddgs import DDGS
from app.services.mcp.server import get_mcp_server
from app.utils.logger import get_logger

logger = get_logger(__name__)

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


# --- Noise-filtering config ----------------------------------------------------

# Tags whose entire subtree is always removed before text extraction.
_STRIP_TAGS = ("script", "style", "nav", "header", "footer",
               "form", "aside", "noscript", "iframe")

# Elements whose class or id attribute matches any of these patterns are also
# removed.  Catches login boxes, cookie banners, modals, sidebars, etc.
_NOISE_ATTR_RE = re.compile(
    r"login|signup|sign-up|cookie|sidebar|modal|popup|consent|overlay|banner",
    re.IGNORECASE,
)

# Common stop-words (EN + FR) ignored when extracting query keywords.
_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "shall",
    "should", "may", "might", "can", "could", "of", "in", "to", "for",
    "on", "with", "at", "by", "from", "as", "into", "through", "during",
    "what", "which", "who", "whom", "this", "that", "these", "those",
    "and", "but", "or", "not", "no", "so", "if", "then", "than",
    "le", "la", "les", "un", "une", "des", "du", "de", "et", "en",
    "que", "qui", "dans", "par", "pour", "sur", "avec", "ce", "cette",
    "est", "sont", "pas", "plus", "mais", "donc", "comme", "aussi",
}


def _filter_relevant(text: str, query: str) -> str:
    """Keep only sentences that are plausibly related to *query*.

    Heuristics (applied per sentence):
      - < 20 chars  → always drop  (fragments, nav labels, button text)
      - ≥ 80 chars  → always keep  (real paragraphs)
      - 20-79 chars → keep only if at least one non-stop query word appears
    """
    if not query:
        return text

    # Extract meaningful words from the query (lower, no punctuation)
    keywords = {
        w for w in re.sub(r"[^\w\s]", "", query).lower().split()
        if w not in _STOPWORDS and len(w) > 2
    }
    if not keywords:
        return text  # nothing to filter on

    # Split on sentence-ending punctuation or double newline
    sentences = re.split(r"(?<=[.!?])\s+|\n\n+", text)
    kept = []
    for s in sentences:
        s = s.strip()
        if len(s) < 20:
            continue
        if len(s) >= 80:
            kept.append(s)
            continue
        # Medium-length: keep only if at least one keyword appears
        lower_s = s.lower()
        if any(kw in lower_s for kw in keywords):
            kept.append(s)

    return " ".join(kept)


# --- Content extraction --------------------------------------------------------

async def _fetch_page_content(url: str, query: str, max_chars: int = 2000) -> str | None:
    """Fetch a single URL and extract text relevant to *query*.

    Pipeline:
      1. Strip known-noise tags (_STRIP_TAGS).
      2. Strip elements whose class/id matches _NOISE_ATTR_RE.
      3. Extract plain text.
      4. Filter sentences by relevance to the query.
    Returns None on any failure or if nothing survives filtering.
    """
    try:
        async with httpx.AsyncClient(timeout=10, headers=_HEADERS) as client:
            response = await client.get(url)
            if response.status_code != 200:
                return None
            tree = lxml_html.fromstring(response.text)

            # 1. Remove structural-noise tags (list() avoids mutation-skip bug)
            for el in list(tree.iter(*_STRIP_TAGS)):
                el.drop_tree()

            # 2. Remove elements with noisy class/id attributes
            for el in list(tree.iter()):
                for attr in ("class", "id"):
                    val = el.get(attr, "")
                    if val and _NOISE_ATTR_RE.search(val):
                        el.drop_tree()
                        break

            # 3. Plain-text extraction
            text = " ".join(tree.text_content().split())
            if not text.strip():
                return None

            # 4. Keep only sentences relevant to the user query
            text = _filter_relevant(text, query)
            text = text.strip()[:max_chars]
            return text if text else None
    except Exception:
        return None


async def _enrich_results(results: list, query: str, max_fetch: int = 3) -> list:
    """Fetch full page content for the top N results. Falls back to DDG snippet on failure."""
    targets = [(i, r.get("href", "")) for i, r in enumerate(results[:max_fetch]) if r.get("href")]
    if not targets:
        return results

    pages = await asyncio.gather(
        *[_fetch_page_content(url, query) for _, url in targets],
        return_exceptions=True
    )

    enriched = list(results)
    for (i, url), content in zip(targets, pages):
        if isinstance(content, str) and content:
            enriched[i] = {**enriched[i], "body": content}
            logger.info(f"[CONTENT FETCH] #{i+1}: {len(content)} chars from {url}")
        else:
            logger.info(f"[CONTENT FETCH] #{i+1}: fallback to snippet")

    return enriched


# --- Shared helper -------------------------------------------------------------

async def _ddgs_search(query: str, search_type: str, max_results: int = 5) -> str:
    """
    Run any DuckDuckGo search type and return formatted results.
    search_type must be one of: text, images, news, videos
    For text searches, page content is fetched from the top 3 URLs to enrich snippets.
    """
    def _search():
        with DDGS() as ddgs:
            search_func = getattr(ddgs, search_type)
            return search_func(query, max_results=max_results, region="fr-fr")

    try:
        results = await asyncio.to_thread(_search)
    except Exception as e:
        return f"Search failed: {str(e)}. Please try again."

    if not results:
        return f"No {search_type} results found for this query."

    if search_type == "text":
        results = await _enrich_results(results, query)

    return _format_results(results, search_type)


def _format_results(results: list, search_type: str) -> str:
    """
    Format results based on type.
    Each type returns different fields from DuckDuckGo:
      text   -> title, body, href
      images -> title, src (image URL), href (page URL)
      news   -> title, body, url, date
      videos -> title, url, duration, content
    """
    output = []
    for i, r in enumerate(results, 1):
        if search_type == "text":
            output.append(f"{i}. {r['title']}\n   URL: {r['href']}\n   {r['body']}")
        elif search_type == "images":
            output.append(f"{i}. {r['title']}\n   Image: {r['src']}\n   Page: {r['href']}")
        elif search_type == "news":
            output.append(f"{i}. {r['title']}\n   URL: {r['url']}\n   Date: {r.get('date', 'N/A')}\n   {r['body']}")
        elif search_type == "videos":
            output.append(f"{i}. {r['title']}\n   URL: {r['url']}\n   Duration: {r.get('duration', 'N/A')}\n   {r.get('content', '')}")
    return "\n\n".join(output)


# --- Tool handlers -----------------------------------------------------------

async def web_search(query: str, max_results: int = 5) -> str:
    """Search the web for text/pages."""
    return await _ddgs_search(query, "text", max_results)


async def image_search(query: str, max_results: int = 5) -> str:
    """Search for images."""
    return await _ddgs_search(query, "images", max_results)


async def news_search(query: str, max_results: int = 5) -> str:
    """Search for news articles."""
    return await _ddgs_search(query, "news", max_results)


async def video_search(query: str, max_results: int = 5) -> str:
    """Search for videos."""
    return await _ddgs_search(query, "videos", max_results)


# --- Registration ------------------------------------------------------------

_SEARCH_SCHEMA = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "The search query"},
        "max_results": {"type": "integer", "description": "Number of results (default 5)"}
    },
    "required": ["query"]
}


def setup_web_search():
    """Register all search tools on the MCPServer so they are reachable
    via the MCP protocol (list_tools / call_tool handlers)."""
    server = get_mcp_server()
    server.register_tool(
        name="web_search",
        description="Search the web for text/pages. Use for general search requests.",
        handler=web_search,
        input_schema=_SEARCH_SCHEMA
    )
    server.register_tool(
        name="image_search",
        description="Search for images. Use when user asks for images, photos, or pictures.",
        handler=image_search,
        input_schema=_SEARCH_SCHEMA
    )
    server.register_tool(
        name="news_search",
        description="Search for news articles. Use when user asks for news or latest updates.",
        handler=news_search,
        input_schema=_SEARCH_SCHEMA
    )
    server.register_tool(
        name="video_search",
        description="Search for videos. Use when user asks to find or watch videos.",
        handler=video_search,
        input_schema=_SEARCH_SCHEMA
    )
