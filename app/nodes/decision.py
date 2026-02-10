import json
import re
from typing import Dict, Any
from langchain_core.messages import HumanMessage, SystemMessage
from app.utils.state import AgentState
from app.utils import llm_factory
from app.utils.logger import get_logger
from config import load_config

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Keyword fallback -- web_search only
# ---------------------------------------------------------------------------
_WEB_SEARCH_KEYWORDS = ["search", "find", "look up", "recherche", "cherche", "trouve"]
_WEB_SEARCH_PATTERN = r"(?:search|find|look\s+up|recherche\w*|cherche\w*|trouve\w*)\s+(?:(?:for|pour|sur|de)\s+)?(.+)"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _preview_text(value: Any, limit: int = 800) -> str:
    text = str(value)
    if len(text) > limit:
        return f"{text[:limit]}...(truncated)"
    return text


def _extract_json_payload(content: Any) -> Dict[str, Any]:
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict):
                text_part = part.get("text")
                if text_part is not None:
                    parts.append(str(text_part))
            else:
                parts.append(str(part))
        raw_text = "".join(parts).strip()
    else:
        raw_text = str(content).strip()

    if not raw_text:
        raise ValueError("Empty model output")

    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        start = raw_text.find("{")
        end = raw_text.rfind("}")
        if start < 0 or end < 0 or end <= start:
            raise ValueError("No JSON object found")
        return json.loads(raw_text[start : end + 1])


def _build_doc_request(context: Dict[str, Any], message_text: str) -> Dict[str, Any]:
    doc_request = {
        "text": context.get("text", "") or message_text,
        "topK": context.get("topK", 8),
        "language": context.get("language", "auto"),
        "mode": context.get("mode", "fast"),
    }
    if context.get("documentId"):
        doc_request["documentId"] = context["documentId"]
    return doc_request


def _build_doc_structure_request(context: Dict[str, Any], message_text: str) -> Dict[str, Any]:
    """Build doc_structure request from context."""
    return {
        "text": context.get("text", "") or message_text,
        "mode": context.get("mode", "fast"),
        "language": context.get("language", "auto"),
        "detail_level": context.get("detail_level", "medium"),
    }


def _keyword_fallback(message_text: str) -> dict | None:
    """Keyword-based fallback: routes to web_search only."""
    if any(kw in message_text for kw in _WEB_SEARCH_KEYWORDS):
        match = re.search(_WEB_SEARCH_PATTERN, message_text)
        query = match.group(1).strip() if match else message_text
        logger.info(f"[DECISION] keyword fallback -> web_search: {query}")
        return {"route": "web_search", "query": query}
    return None


# ---------------------------------------------------------------------------
# Unified LLM router -- single call for ALL routes
# ---------------------------------------------------------------------------

async def _route_with_llm(
    config: Dict[str, Any],
    message_text: str,
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """Single LLM call that decides between ALL available routes."""
    llm_config = config.get("llm", {})
    llm = llm_factory.get_llm(llm_config)

    context_text = context.get("text")
    system_prompt = (
        "You are a ROUTER. Decide the next route for this request.\n"
        "Return STRICT JSON ONLY. No markdown. No explanations.\n"
        "Schema exactly: {\"route\":\"doc_topics|doc_structure|web_search|response\",\"query\":null|\"search terms\",\"confidence\":0.0}\n"
        "Routes:\n"
        "- route=doc_topics: user wants TOPICS/THEMES from a document.\n"
        "- route=doc_structure: user wants STRUCTURE/PARSING of a document (headings, sections, paragraphs, lists).\n"
        "- route=web_search: user needs information from the internet (news, facts, current data). Set query to search terms.\n"
        "- route=response: general conversation, greetings, math, coding help, anything answerable without tools.\n"
        "Rules:\n"
        "- If context_task is set, follow it.\n"
        "- query is ONLY set when route=web_search, null otherwise.\n"
        "- confidence is 0..1.\n"
        "- No extra keys."
    )

    user_prompt = (
        f"message: {message_text}\n"
        f"context_task: {context.get('task')}\n"
        f"context_text_present: {bool(context_text and str(context_text).strip())}\n"
        f"context_text_preview: {_preview_text(context_text) if context_text else ''}"
    )

    model_response = await llm.ainvoke(
        [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
    )
    raw_output = getattr(model_response, "content", model_response)
    payload = _extract_json_payload(raw_output)
    route = payload.get("route")
    query = payload.get("query")
    confidence = payload.get("confidence")

    valid_routes = {"doc_topics", "doc_structure", "web_search", "response"}
    if route not in valid_routes:
        raise ValueError(f"Invalid route: {route}")
    try:
        if confidence is not None:
            confidence = float(confidence)
    except (TypeError, ValueError):
        confidence = None

    logger.info(f"[DECISION] LLM router -> {route} (confidence={confidence})")
    return {"route": route, "query": query, "confidence": confidence}


# ---------------------------------------------------------------------------
# Decision node
# ---------------------------------------------------------------------------

async def decision_node(state: AgentState) -> Dict[str, Any]:
    """
    Unified routing with clear priority:
    1. Error passthrough
    2. Deterministic routing (explicit context.task)
    3. LLM-based intelligent routing (single call)
    4. Keyword fallback
    5. Default: response
    """
    messages = state.get("messages", [])
    context = state.get("context", {})

    # --- 1. Error passthrough ---
    if state.get("error"):
        return {"error": state["error"]}

    last_message = messages[-1] if messages else None
    last_message_text = last_message.content if isinstance(last_message, HumanMessage) else ""

    # --- 2. Deterministic routing (explicit context.task) ---
    # Priority: if the client specifies a task, route directly without LLM call.
    task = context.get("task")

    if task == "doc_topics":
        logger.info(f"[DECISION] deterministic -> doc_topics (context.task={task})")
        doc_request = _build_doc_request(context, last_message_text)
        return {
            "route_key": "doc_topics",
            "doc_topics_request": doc_request,
            "needs_mcp_tools": False,
            "mcp_tools_needed": [],
        }

    if task == "doc_structure":
        logger.info(f"[DECISION] deterministic -> doc_structure (context.task={task})")
        doc_request = _build_doc_structure_request(context, last_message_text)
        return {
            "route_key": "doc_structure",
            "doc_structure_request": doc_request,
            "needs_mcp_tools": False,
            "mcp_tools_needed": [],
        }

    # --- 3. LLM-based intelligent routing ---
    if isinstance(last_message, HumanMessage):
        config = state.get("config") or load_config()
        try:
            route_result = await _route_with_llm(config, last_message_text, context)
        except Exception as e:
            logger.warning(f"[DECISION] LLM routing failed ({e}), trying keyword fallback")
            route_result = None

        if route_result:
            route = route_result["route"]

            if route == "doc_topics":
                doc_request = _build_doc_request(context, last_message_text)
                return {
                    "route_key": "doc_topics",
                    "doc_topics_request": doc_request,
                    "needs_mcp_tools": False,
                    "mcp_tools_needed": [],
                }

            if route == "doc_structure":
                doc_request = _build_doc_structure_request(context, last_message_text)
                return {
                    "route_key": "doc_structure",
                    "doc_structure_request": doc_request,
                    "needs_mcp_tools": False,
                    "mcp_tools_needed": [],
                }

            if route == "web_search":
                query = route_result.get("query") or last_message_text
                logger.info(f"[DECISION] -> web_search: {query}")
                return {
                    "route_key": None,
                    "needs_mcp_tools": True,
                    "mcp_tools_needed": [{"name": "web_search", "arguments": {"query": query}, "id": "web_search_1"}],
                }

        # --- 4. Keyword fallback ---
        fallback = _keyword_fallback(last_message_text.lower())
        if fallback:
            query = fallback.get("query", last_message_text)
            return {
                "route_key": None,
                "needs_mcp_tools": True,
                "mcp_tools_needed": [{"name": "web_search", "arguments": {"query": query}, "id": "web_search_1"}],
            }

    # --- 5. Default: generate response ---
    logger.info("[DECISION] -> response (default)")
    return {
        "route_key": None,
        "needs_mcp_tools": False,
        "ready_for_response": True,
    }
