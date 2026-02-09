import json
import re
import time
from typing import Dict, Any
from langchain_core.messages import HumanMessage, SystemMessage
from app.utils import llm_factory
from app.utils.llm_factory import get_llm_with_fallback
from app.utils.state import AgentState
from config import load_config
from app.utils.logger import get_logger
from app.utils.workflow_observability import log_decision_simple

logger = get_logger(__name__)


# ===========================================================================
# Helper functions
# ===========================================================================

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
    """Build doc_structure request from context"""
    doc_request = {
        "text": context.get("text", "") or message_text,
        "mode": context.get("mode", "fast"),
        "language": context.get("language", "auto"),
        "detail_level": context.get("detail_level", "medium"),
    }
    return doc_request


async def _route_with_llm(
    config: Dict[str, Any],
    message_text: str,
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """Route using LLM for doc_topics / weather detection (teammate's router)."""
    llm_config = config.get("llm", {})
    llm = llm_factory.get_llm(llm_config)

    context_text = context.get("text")
    system_prompt = (
        "You are a ROUTER. Decide the next route for this request.\n"
        "Return STRICT JSON ONLY. No markdown. No explanations.\n"
        "Schema exactly: {\"route\":\"doc_topics|doc_structure|response|mcp_tools\",\"tool\":null|\"weather\",\"confidence\":0.0}\n"
        "Rules:\n"
        "- route=doc_topics when the user wants TOPICS/THEMES from a document.\n"
        "- route=doc_structure when the user wants STRUCTURE/PARSING of a document (headings, sections, paragraphs).\n"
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

    if route not in {"doc_topics", "doc_structure", "response", "mcp_tools"}:
        raise ValueError("Invalid route")
    if tool not in (None, "weather"):
        raise ValueError("Invalid tool")
    try:
        if confidence is not None:
            confidence = float(confidence)
    except (TypeError, ValueError):
        confidence = None

    return {"route": route, "tool": tool, "confidence": confidence}


# ===========================================================================
# Web search + Calendar helpers — routing prompt + keyword fallback
# ===========================================================================

def _build_web_calendar_routing_prompt() -> str:
    """Build the routing prompt with current date/time injected."""
    import datetime as _dt
    now = _dt.datetime.now()
    today = now.strftime("%Y-%m-%d")
    current_time = now.strftime("%H:%M")
    tomorrow = (now + _dt.timedelta(days=1)).strftime("%Y-%m-%d")

    return f"""\
You are a routing assistant. Analyze the user's message and decide which tools are needed.

Current date: {today}
Current time: {current_time}
Tomorrow: {tomorrow}

Available tools:
- web_search: Search the web for information, news, facts
- calendar_list: Show upcoming events from user's calendar
- calendar_create: Add a new event to user's calendar
- calendar_update: Modify an existing event (change time, location, description)
- calendar_delete: Remove an event from user's calendar
- calendar_search: Find a specific event by keyword

CRITICAL OUTPUT RULES:
- Output ONLY valid JSON — NO explanations, NO comments, NO text before or after
- Do NOT write "Here is the JSON:" or "I hope this helps" or any other text
- JUST the JSON object, nothing else

ANALYSIS STEPS — follow these before answering:
1. What is the user asking for? (information? schedule action? both?)
2. Does the request need external information from the internet? (yes/no)
3. Does the request involve the user's calendar? (yes/no)
4. Based on 2 and 3, pick the right tool(s).
5. **IMPORTANT**: Enhance queries and event titles to be more specific and meaningful.

Query Enhancement Rules:
- **web_search**: Transform vague queries into specific, searchable queries
  - Add context words to clarify intent (who, what, when, why)
  - Example: "jeffrey epstein" → "jeffrey epstein biographie crimes réseau"
  - Example: "bitcoin" → "prix bitcoin aujourd'hui 2026"
  - Example: "météo" → "météo Paris aujourd'hui"

- **calendar_create**: Generate meaningful event titles from context
  - Extract names, purpose, or key details
  - Keep it concise but descriptive (2-5 words max)
  - Example: "réunion avec Pierre" → "Réunion avec Pierre"
  - Example: "appelle le client demain" → "Appel client"
  - Example: "rdv dentiste" → "Rendez-vous dentiste"

Respond with ONLY a valid JSON object:
- Single tool: {{"tool": "web_search", "query": "..."}}
- Calendar list: {{"tool": "calendar_list", "time_min": "{today}", "max_results": 5}}
- Calendar create: {{"tool": "calendar_create", "summary": "...", "start_time": "lundi prochain à 14h", "description": "..."}}
- Calendar update: {{"tool": "calendar_update", "summary": "...", "start_time": "mercredi à 15h30", "location": "..."}}
- Calendar delete: {{"tool": "calendar_delete", "summary": "...", "start_time": "..."}}
- Calendar search: {{"tool": "calendar_search", "query": "..."}}
- Multiple tools (chained): {{"tools": [
    {{"tool": "web_search", "query": "..."}},
    {{"tool": "calendar_create", "summary": "...", "start_time": "vendredi à 10h", "depends_on": "web_search"}}
  ]}}
- No tool needed: {{"tool": "none"}}

Date/time format for start_time:
- Preferred: Use relative dates like "lundi prochain à 14h", "mercredi à 15h30", "demain à 10h"
- Weekdays: lundi, mardi, mercredi, jeudi, vendredi, samedi, dimanche (+ "prochain" if needed)
- Also accepted: "YYYY-MM-DD HH:MM" (e.g. "{tomorrow} 14:00")
- If no time specified, just use "lundi prochain" (default 09:00 will be applied)

Examples with Query Enhancement:

Single task examples:
- "jeffrey epstein" → {{"tool": "web_search", "query": "jeffrey epstein biographie crimes affaire"}}
- "c'est quoi le prix du bitcoin?" → {{"tool": "web_search", "query": "prix bitcoin 2026 cours actuel"}}
- "ajoute une réunion lundi à 14h intitulé Daily" → {{"tool": "calendar_create", "summary": "Daily", "start_time": "lundi à 14h"}}
- "ajoute une réunion mercredi prochain à 15h30 avec Hamza" → {{"tool": "calendar_create", "summary": "Réunion avec Hamza", "start_time": "mercredi prochain à 15h30"}}
- "rappel pour appeler maman demain 10h" → {{"tool": "calendar_create", "summary": "Appeler maman", "start_time": "demain à 10h"}}
- "montre mon agenda de demain" → {{"tool": "calendar_list", "time_min": "{tomorrow}"}}
- "modifier la réunion avec Pierre pour 19h" → {{"tool": "calendar_update", "summary": "Pierre", "start_time": "19h"}}
- "supprime la réunion Daily" → {{"tool": "calendar_delete", "summary": "Daily"}}

Multi-task examples (use "tools" array with depends_on):
- "cest quoi INSTADEEP et ajoute moi un evenement intitulé InstaDeep le vendredi prochain" → {{"tools": [{{"tool": "web_search", "query": "INSTADEEP entreprise intelligence artificielle"}}, {{"tool": "calendar_create", "summary": "InstaDeep", "start_time": "vendredi prochain", "depends_on": "web_search"}}]}}
- "recherche les conférences IA à Paris et crée un événement" → {{"tools": [{{"tool": "web_search", "query": "conférences intelligence artificielle Paris 2026"}}, {{"tool": "calendar_create", "summary": "Conférence IA Paris", "start_time": "à définir", "depends_on": "web_search"}}]}}

Rules:
- **web_search**: Always enhance query with context keywords (who, what, why, when)
- **calendar_create**: Extract a short, meaningful event title (2-5 words), not the full message
- Keep queries in the same language the user wrote in
- If unsure, default to {{"tool": "none"}}
"""

_WEB_SEARCH_KEYWORDS = ["search", "find", "look up", "recherche", "cherche", "trouve"]
_WEB_SEARCH_PATTERN = r"(?:search|find|look\s+up|recherche\w*|cherche\w*|trouve\w*)\s+(?:(?:for|pour|sur|de)\s+)?(.+)"

_CALENDAR_KEYWORDS = {
    "agenda": "calendar_list",
    "calendrier": "calendar_list",
    "schedule": "calendar_list",
    "événement": "calendar_list",
    "réunion": "calendar_search",
    "meeting": "calendar_search",
    "rendez-vous": "calendar_search",
    "ajoute": "calendar_create",
    "crée": "calendar_create",
    "add": "calendar_create",
    "create": "calendar_create",
    "modifie": "calendar_update",
    "modifier": "calendar_update",
    "change": "calendar_update",
    "update": "calendar_update",
    "déplace": "calendar_update",
    "reporte": "calendar_update",
    "annule": "calendar_delete",
    "supprime": "calendar_delete",
    "cancel": "calendar_delete",
    "delete": "calendar_delete",
}


async def _route_web_calendar(message_text: str, llm_config: dict) -> dict | None:
    """
    LLM routing for web_search and calendar tools.

    Returns:
        dict with tool info, or None on failure.
    """
    try:
        llm = get_llm_with_fallback({**llm_config, "temperature": 0})
        response = await llm.ainvoke([
            SystemMessage(content=_build_web_calendar_routing_prompt()),
            HumanMessage(content=message_text)
        ])

        raw = response.content.strip()
        # Strip markdown fences if present
        raw = re.sub(r"^```json\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)

        # Extract JSON even if LLM adds text before/after
        # Look for first { to last } to handle "Here is the JSON: {...} Hope this helps!"
        try:
            result = json.loads(raw)
        except json.JSONDecodeError:
            # Try to extract JSON from surrounding text
            start = raw.find("{")
            end = raw.rfind("}")
            if start >= 0 and end > start:
                json_str = raw[start:end+1]
                result = json.loads(json_str)
            else:
                raise

        logger.info(f"[DECISION] web/calendar LLM routing: {result}")
        return result

    except Exception as e:
        logger.warning(f"[DECISION] web/calendar LLM routing failed ({e}), falling back to keywords")
        return None


def _extract_event_title(message_text: str) -> str:
    """Extract event title from user message using patterns like 'intitulé X', 'appelé X', etc."""
    # Patterns to extract event title
    patterns = [
        r"intitulé\s+([^\s]+(?:\s+[^\s]+)*?)(?:\s+le|\s+à|\s+pour|$)",  # "intitulé X le vendredi"
        r"appelé\s+([^\s]+(?:\s+[^\s]+)*?)(?:\s+le|\s+à|\s+pour|$)",   # "appelé X à 10h"
        r"nommé\s+([^\s]+(?:\s+[^\s]+)*?)(?:\s+le|\s+à|\s+pour|$)",    # "nommé X"
        r"titled?\s+([^\s]+(?:\s+[^\s]+)*?)(?:\s+on|\s+at|\s+for|$)",  # "titled X on friday"
        r"called\s+([^\s]+(?:\s+[^\s]+)*?)(?:\s+on|\s+at|\s+for|$)",   # "called X at 10am"
    ]

    for pattern in patterns:
        match = re.search(pattern, message_text, re.IGNORECASE)
        if match:
            title = match.group(1).strip()
            # Remove trailing punctuation
            title = re.sub(r'[,;.!?]+$', '', title)
            if title:
                return title

    # Fallback: use first 5 words if no pattern matched
    words = message_text.split()[:5]
    return " ".join(words) if words else message_text


def _keyword_fallback_web_calendar(message_text: str) -> dict | None:
    """
    Keyword fallback for web_search and calendar tools when LLM routing fails.
    """
    text_lower = message_text.lower()

    # Check calendar keywords first (more specific)
    for keyword, tool in _CALENDAR_KEYWORDS.items():
        if keyword in text_lower:
            logger.info(f"[DECISION] keyword fallback -> {tool}")
            if tool == "calendar_list":
                return {"tool": "calendar_list", "max_results": 10}
            elif tool == "calendar_create":
                # Extract event title instead of using full message
                summary = _extract_event_title(message_text)
                logger.info(f"[DECISION] extracted event title: '{summary}'")
                return {"tool": "calendar_create", "summary": summary, "start_time": "demain"}
            elif tool == "calendar_search":
                return {"tool": "calendar_search", "query": message_text}
            elif tool == "calendar_update":
                return {"tool": "calendar_update", "summary": message_text}
            elif tool == "calendar_delete":
                return {"tool": "calendar_delete", "summary": message_text}

    # Then check web_search keywords
    for keyword in _WEB_SEARCH_KEYWORDS:
        if keyword in text_lower:
            match = re.search(_WEB_SEARCH_PATTERN, message_text, re.IGNORECASE)
            query = match.group(1).strip() if match else message_text
            logger.info(f"[DECISION] keyword fallback -> web_search: {query}")
            return {"tool": "web_search", "query": query}

    return None


# ===========================================================================
# Unified decision node
# ===========================================================================

async def decision_node(state: AgentState) -> Dict[str, Any]:
    """
    Unified routing:
    1. Deterministic doc_topics from context.task  (teammate)
    2. LLM routing for doc_topics / weather        (teammate)
    3. LLM routing for web_search / calendar       (web_search issue)
    4. Keyword fallback for web_search / calendar   (web_search issue)
    5. Default: no tool → response
    """
    messages = state.get("messages", [])
    context = state.get("context", {})

    # --- Propagate existing errors ---
    if state.get("error"):
        return {"error": state["error"]}

    last_message = messages[-1] if messages else None
    last_message_text = last_message.content if isinstance(last_message, HumanMessage) else ""

    # --- 1. Deterministic doc_topics from context.task (teammate) ---
    if context.get("task") == "doc_topics":
        doc_request = _build_doc_request(context, last_message_text)
        return {
            "route_key": "doc_topics",
            "doc_topics_request": doc_request,
            "needs_mcp_tools": False,
            "mcp_tools_needed": [],
        }

    # --- 1b. Deterministic doc_structure from context.task ---
    if context.get("task") == "doc_structure":
        doc_request = _build_doc_structure_request(context, last_message_text)
        return {
            "route_key": "doc_structure",
            "doc_structure_request": doc_request,
            "needs_mcp_tools": False,
            "mcp_tools_needed": [],
        }

    # Early exit if not a HumanMessage
    if not isinstance(last_message, HumanMessage):
        return {"needs_mcp_tools": False, "ready_for_response": True}

    message_text = last_message.content
    config = state.get("config") or load_config()
    llm_config = config.get("llm", {})

    # Start timing for observability
    start_time = time.time()
    routing_method = None
    original_query = None
    enhanced_query = None

    # --- 2. LLM routing for web_search / calendar (FIRST — more specific tools) ---
    route = await _route_web_calendar(message_text, llm_config)

    if route is not None:
        routing_method = "llm"
        # Track query enhancement for web_search
        if route.get("tool") == "web_search":
            original_query = message_text
            enhanced_query = route.get("query", message_text)

    # --- 3. Keyword fallback for web_search / calendar ---
    if route is None:
        route = _keyword_fallback_web_calendar(message_text)
        if route is not None:
            routing_method = "keyword_fallback"

    # If web/calendar found a tool, use it
    if route is not None and route.get("tool") != "none":
        pass  # Will be handled below (single/multiple tool logic)
    else:
        # --- 4. LLM routing for doc_topics / weather (teammate — less specific) ---
        route = None  # Reset
        routing_method = "llm_fallback"
        try:
            route_result = await _route_with_llm(config, message_text, context)

            if route_result["route"] == "doc_topics":
                doc_request = _build_doc_request(context, message_text)
                return {
                    "route_key": "doc_topics",
                    "doc_topics_request": doc_request,
                    "needs_mcp_tools": False,
                    "mcp_tools_needed": [],
                }

            if route_result["route"] == "doc_structure":
                doc_request = _build_doc_structure_request(context, message_text)
                return {
                    "route_key": "doc_structure",
                    "doc_structure_request": doc_request,
                    "needs_mcp_tools": False,
                    "mcp_tools_needed": [],
                }

            if route_result["route"] == "mcp_tools" and route_result["tool"] == "weather":
                duration_ms = (time.time() - start_time) * 1000
                log_decision_simple(
                    message_text,
                    {"tool": "weather"},
                    routing_method,
                    duration_ms
                )
                return {
                    "needs_mcp_tools": True,
                    "mcp_tools_needed": [{"name": "weather", "arguments": {}, "id": "1"}],
                }
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            log_decision_simple(
                message_text,
                {"tool": "none"},
                "error",
                duration_ms,
                error=str(e)
            )

    # --- 5. No tool needed ---
    duration_ms = (time.time() - start_time) * 1000
    log_decision_simple(
        message_text,
        {"tool": "none"},
        routing_method or "default",
        duration_ms
    )
    logger.info("[DECISION] -> no tool, routing to LLM response")
    return {"needs_mcp_tools": False, "ready_for_response": True}

    # --- Multiple tools (chained) ---
    if "tools" in route:
        tools_needed = []
        for i, tool_spec in enumerate(route["tools"]):
            tools_needed.append({
                "name": tool_spec["tool"],
                "arguments": {k: v for k, v in tool_spec.items() if k not in ("tool", "depends_on")},
                "id": f"{tool_spec['tool']}_{i}",
                "depends_on": tool_spec.get("depends_on")
            })

        duration_ms = (time.time() - start_time) * 1000
        log_decision_simple(
            message_text,
            route,
            routing_method or "llm",
            duration_ms,
            original_query,
            enhanced_query
        )
        logger.info(f"[DECISION] -> multiple tools: {[t['name'] for t in tools_needed]}")
        return {"needs_mcp_tools": True, "mcp_tools_needed": tools_needed}

    # --- Single tool ---
    tool_name = route.get("tool")
    arguments = {k: v for k, v in route.items() if k != "tool"}

    duration_ms = (time.time() - start_time) * 1000
    log_decision_simple(
        message_text,
        route,
        routing_method or "llm",
        duration_ms,
        original_query,
        enhanced_query
    )
    logger.info(f"[DECISION] -> {tool_name}: {arguments}")
    return {
        "needs_mcp_tools": True,
        "mcp_tools_needed": [{
            "name": tool_name,
            "arguments": arguments,
            "id": f"{tool_name}_1"
        }]
    }
