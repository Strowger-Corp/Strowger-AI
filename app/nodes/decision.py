import json
import re
from typing import Dict, Any
from langchain_core.messages import HumanMessage, SystemMessage
from app.utils.state import AgentState
from app.utils.llm_factory import get_llm
from app.utils.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# LLM routing prompt
# ---------------------------------------------------------------------------
_ROUTING_PROMPT = """\
You are a routing assistant. Given a user message, decide if a web search is needed.

Respond with ONLY a valid JSON object on a single line — no markdown, no explanation:
- If web search is needed:  {"tool": "web_search", "query": "<search query extracted from the message>"}
- If no web search is needed: {"tool": "none"}

Rules:
- Use web_search when the user asks for information, news, facts, or anything that requires
  looking up current or specific data on the internet.
- Do NOT use web_search for greetings, general knowledge, math, coding help, or questions
  you can answer without the internet.
- Keep the query in the same language the user wrote in.
- Extract only the essential search terms as the query.
"""

# ---------------------------------------------------------------------------
# Keyword fallback -- web_search only (image / news / video removed)
# ---------------------------------------------------------------------------
_WEB_SEARCH_KEYWORDS = ["search", "find", "look up", "recherche", "cherche", "trouve"]
_WEB_SEARCH_PATTERN = r"(?:search|find|look\s+up|recherche\w*|cherche\w*|trouve\w*)\s+(?:(?:for|pour|sur|de)\s+)?(.+)"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _llm_route(message_text: str, llm_config: dict) -> dict | None:
    """Ask the LLM to decide tool vs no-tool.  Returns parsed dict or None on any failure."""
    try:
        llm = get_llm({**llm_config, "temperature": 0})
        response = await llm.ainvoke([
            SystemMessage(content=_ROUTING_PROMPT),
            HumanMessage(content=message_text),
        ])
        raw = response.content.strip()
        # Strip markdown code fences that some models add
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*", "", raw)
            raw = re.sub(r"\s*```$", "", raw)
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            return None
        logger.info(f"[DECISION] LLM routing: {parsed}")
        return parsed
    except Exception as e:
        logger.warning(f"[DECISION] LLM routing failed ({e}), falling back to keywords")
        return None


def _keyword_fallback(message_text: str) -> dict | None:
    """Keyword-based fallback: routes to web_search only."""
    if any(kw in message_text for kw in _WEB_SEARCH_KEYWORDS):
        match = re.search(_WEB_SEARCH_PATTERN, message_text)
        query = match.group(1).strip() if match else message_text
        logger.info(f"[DECISION] keyword fallback -> web_search: {query}")
        return {"tool": "web_search", "query": query}
    return None


# ---------------------------------------------------------------------------
# Main decision node
# ---------------------------------------------------------------------------

async def decision_node(state: AgentState) -> Dict[str, Any]:
    """
    Route the message: LLM decides tool vs no-tool.
    Falls back to keyword matching for web_search if the LLM call fails.
    """
    messages = state.get("messages", [])
from typing import Dict, Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.utils import llm_factory
from app.utils.state import AgentState
from config import load_config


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


async def _route_with_llm(
    config: Dict[str, Any],
    message_text: str,
    context: Dict[str, Any],
) -> Dict[str, Any]:
    llm_config = config.get("llm", {})
    llm = llm_factory.get_llm(llm_config)

    context_text = context.get("text")
    system_prompt = (
        "You are a ROUTER. Decide the next route for this request.\n"
        "Return STRICT JSON ONLY. No markdown. No explanations.\n"
        "Schema exactly: {\"route\":\"doc_topics|response|mcp_tools\",\"tool\":null|\"weather\",\"confidence\":0.0}\n"
        "Rules:\n"
        "- route=doc_topics when the user wants important topics from a document OR when context.text is provided.\n"
        "- route=mcp_tools with tool=weather only if the user asks for weather.\n"
        "- Otherwise route=response.\n"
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
    tool = payload.get("tool")
    confidence = payload.get("confidence")

    if route not in {"doc_topics", "response", "mcp_tools"}:
        raise ValueError("Invalid route")
    if tool not in (None, "weather"):
        raise ValueError("Invalid tool")
    try:
        if confidence is not None:
            confidence = float(confidence)
    except (TypeError, ValueError):
        confidence = None

    return {"route": route, "tool": tool, "confidence": confidence}


async def decision_node(state: AgentState) -> Dict[str, Any]:
    """
    LLM routing:
    - LLM decides doc_topics vs tools vs response
    - Explicit context.task=doc_topics stays deterministic
    """
    messages = state.get("messages", [])
    context = state.get("context", {})

    if state.get("error"):
        return {"error": state["error"]}

    last_message = messages[-1] if messages else None

    if isinstance(last_message, HumanMessage):
        message_text = last_message.content

        # Legacy: weather placeholder (not a real tool yet)
        if "weather" in message_text.lower():
            logger.info("[DECISION] weather placeholder triggered")
            return {
                "needs_mcp_tools": True,
                "mcp_tools_needed": [{"name": "weather", "arguments": {}, "id": "weather_1"}]
            }

        # Primary: LLM routing
        llm_config = state.get("context", {}).get("llm", {})
        routing = await _llm_route(message_text, llm_config)

        # Fallback if LLM failed or returned non-dict
        if routing is None:
            routing = _keyword_fallback(message_text.lower())

        if routing and routing.get("tool") == "web_search":
            query = routing.get("query", message_text)
            logger.info(f"[DECISION] -> web_search: {query}")
    last_message_text = last_message.content if isinstance(last_message, HumanMessage) else ""

    # Deterministic routing from explicit context task has priority.
    if context.get("task") == "doc_topics":
        doc_request = _build_doc_request(context, last_message_text)
        return {
            "route_key": "doc_topics",
            "doc_topics_request": doc_request,
            "needs_mcp_tools": False,
            "mcp_tools_needed": [],
        }

    if isinstance(last_message, HumanMessage):
        config = state.get("config") or load_config()
        try:
            route_result = await _route_with_llm(config, last_message_text, context)
        except Exception:
            return {
                "route_key": None,
                "needs_mcp_tools": False,
                "ready_for_response": True,
            }

        if route_result["route"] == "doc_topics":
            doc_request = _build_doc_request(context, last_message_text)
            return {
                "route_key": "doc_topics",
                "doc_topics_request": doc_request,
                "needs_mcp_tools": False,
                "mcp_tools_needed": [],
            }

        if route_result["route"] == "mcp_tools" and route_result["tool"] == "weather":
            return {
                "route_key": None,
                "needs_mcp_tools": True,
                "mcp_tools_needed": [{"name": "web_search", "arguments": {"query": query}, "id": "web_search_1"}]
            }

        logger.info("[DECISION] -> no tool, routing to LLM response")

    # No tool needed
                "mcp_tools_needed": [{"name": "weather", "arguments": {}, "id": "1"}],
            }

    # Otherwise, generate response
    return {
        "route_key": None,
        "needs_mcp_tools": False,
        "ready_for_response": True
        "ready_for_response": True,
    }
