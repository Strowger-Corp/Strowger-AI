import json
import re
from datetime import datetime, timedelta
from typing import Dict, Any
from langchain_core.messages import HumanMessage, SystemMessage
from app.utils.state import AgentState
from app.utils import llm_factory
from app.utils.logger import get_logger
from app.utils.observability import DecisionTracker
from config import load_config

logger = get_logger(__name__)

# Keyword fallback — web_search
_WEB_SEARCH_KEYWORDS = ["search", "find", "look up", "recherche", "cherche", "trouve"]
_WEB_SEARCH_PATTERN = r"(?:search|find|look\s+up|recherche\w*|cherche\w*|trouve\w*)\s+(?:(?:for|pour|sur|de)\s+)?(.+)"

# Keyword fallback — calendar
_CALENDAR_KEYWORDS = [
    "agenda", "calendrier", "calendar", "événement", "event",
    "réunion", "reunion", "meeting", "rendez-vous", "rdv",
    "planifier", "planifie", "schedule",
    "rappel", "reminder", "bientot", "bientôt", "soon", "upcoming", "prochain", "next", 
]

# Keyword fallback — doc analysis
_DOC_TOPICS_KEYWORDS = [
    "topics", "thèmes", "themes", "sujets", "sujet",
    "de quoi parle", "about what",
]
_DOC_STRUCTURE_KEYWORDS = [
    "structure", "plan", "sommaire", "outline",
    "headings", "titres", "sections", "paragraphes",
]

_EMAIL_CLASSIFY_KEYWORDS = [
    "classify email", "email importance", "priorité email", "trier email",
    "important email", "email urgent", "classify mail",
]

_EMAIL_REPLY_KEYWORDS = [
    "reply email", "répondre email", "email reply",
    "suggestion réponse", "draft reply", "réponse email",
    "brouillon email", "suggest reply", "réponse suggérée",
]


# Helpers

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


def _build_email_classify_request(context: Dict[str, Any], message_text: str) -> Dict[str, Any]:
    """Build email_classify request from context."""
    return {
        "subject": context.get("subject", ""),
        "body": context.get("body", "") or context.get("text", "") or message_text,
        "sender": context.get("sender", ""),
        "recipients": context.get("recipients", []),
        "user_id": context.get("user_id"),
    }


def _build_email_reply_request(context: Dict[str, Any], message_text: str) -> Dict[str, Any]:
    """Build email_reply request from context."""
    return {
        "subject": context.get("subject", ""),
        "body": context.get("body", "") or context.get("text", "") or message_text,
        "sender": context.get("sender", ""),
        "recipients": context.get("recipients", []),
        "user_id": context.get("user_id"),
        "email_id": context.get("email_id"),
    }


def _keyword_fallback(message_text: str) -> dict | None:
    """Keyword-based fallback routing."""
    lower = message_text.lower() if message_text else ""
    if any(kw in lower for kw in _EMAIL_REPLY_KEYWORDS):
        return {"route": "email_reply"}
    if any(kw in lower for kw in _EMAIL_CLASSIFY_KEYWORDS):
        return {"route": "email_classify"}
    if any(kw in lower for kw in _DOC_TOPICS_KEYWORDS):
        return {"route": "doc_topics"}
    if any(kw in lower for kw in _DOC_STRUCTURE_KEYWORDS):
        return {"route": "doc_structure"}
    if any(kw in lower for kw in _DOC_DEADLINES_KEYWORDS):
        return {"route": "doc_deadlines"}
    if any(kw in lower for kw in _CALENDAR_KEYWORDS):
        return {"route": "calendar_list", "arguments": {}}
    if any(kw in lower for kw in _WEB_SEARCH_KEYWORDS):
        match = re.search(_WEB_SEARCH_PATTERN, lower)
        query = match.group(1).strip() if match else message_text
        return {"route": "web_search", "query": query}
    return None


# Calendar tool call builder

_CALENDAR_ROUTE_TO_TOOL = {
    "calendar_list": "calendar_list",
    "calendar_create": "calendar_create",
    "calendar_delete": "calendar_delete",
    "calendar_update": "calendar_update",
    "calendar_search": "calendar_search",
    "calendar_prioritize": "calendar_prioritize",
    "calendar_reminder": "calendar_reminder",
}

_CALENDAR_ARG_KEYS = {
    "calendar_list": ["time_min", "time_max", "max_results"],
    "calendar_create": ["summary", "start_time", "end_time", "description", "location"],
    "calendar_delete": ["event_id", "summary", "time_min", "start_time"],
    "calendar_update": ["summary", "start_time", "end_time", "description", "location"],
    "calendar_search": ["query", "max_results"],
    "calendar_prioritize": ["time_min", "time_max", "max_results"],
    "calendar_reminder": ["hours_ahead", "max_results"],
}


def _build_calendar_tool_call(
    route: str, payload: Dict[str, Any], fallback_text: str
) -> tuple[str, Dict[str, Any]]:
    """Build (tool_name, arguments) from the LLM routing payload."""
    tool_name = _CALENDAR_ROUTE_TO_TOOL[route]
    allowed_keys = _CALENDAR_ARG_KEYS[route]
    arguments = {k: v for k, v in payload.items() if k in allowed_keys and v is not None}

    if route == "calendar_search" and "query" not in arguments:
        arguments["query"] = fallback_text

    return tool_name, arguments


# Build MCP tool call from LLM-returned tool object

def _tool_payload_to_mcp_call(tool_obj: Dict[str, Any], fallback_text: str, idx: int) -> Dict[str, Any]:
    """Convert a single LLM tool object to the mcp_tools_needed format."""
    route = tool_obj.get("route")
    depends_on = tool_obj.get("depends_on")

    if route == "web_search":
        query = tool_obj.get("query") or fallback_text
        call = {"name": "web_search", "arguments": {"query": query}, "id": f"web_search_{idx}"}
    elif route and route.startswith("calendar_"):
        tool_name, arguments = _build_calendar_tool_call(route, tool_obj, fallback_text)
        call = {"name": tool_name, "arguments": arguments, "id": f"{tool_name}_{idx}"}
    else:
        return {}

    if depends_on:
        call["depends_on"] = depends_on
    return call


# LLM router

_VALID_ROUTES = {
    "doc_topics", "doc_structure", "email_classify", "email_reply",
    "web_search", "response",
    "calendar_list", "calendar_create", "calendar_delete",
    "calendar_update", "calendar_search",
    "calendar_prioritize", 
}


def _build_system_prompt(context: Dict[str, Any]) -> str:
    """Build routing system prompt with current date/time."""
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    current_time = now.strftime("%H:%M")
    tomorrow = (now + timedelta(days=1)).strftime("%Y-%m-%d")

    context_text = context.get("text")
    has_document = bool(context_text and str(context_text).strip())

    return (
        "You are a routing assistant. Analyze the user's message and decide which route to use.\n\n"
        f"Current date: {today}\n"
        f"Current time: {current_time}\n"
        f"Tomorrow: {tomorrow}\n"
        f"Document attached: {has_document}\n\n"

        "Available routes:\n"
        "- route=web_search: Search the web for information, news, facts. Add \"query\":\"enhanced search terms\".\n"
        "- route=calendar_list: Show ALL upcoming events for a DATE RANGE (today, this week, next month). For VIEWING full agenda/schedule.\n"
        "- route=calendar_reminder: Get IMMINENT meetings (next 2 hours) with smart context (priority, participants, location). Use for \"bientôt\", \"soon\", \"prochaines heures\", \"what's next\", \"coming up\". Add optionally \"hours_ahead\" (default 2).\n"
        "- route=calendar_create: Add a new event. Add \"summary\":\"short title\", \"start_time\":\"relative or ISO\". Optionally \"end_time\", \"description\", \"location\".\n"
        "- route=calendar_update: Modify an existing event. Add \"summary\":\"title\" and changed fields.\n"
        "- route=calendar_delete: Remove an event. Add \"summary\":\"title\" or \"event_id\".\n"
        "- route=calendar_search: Find a specific event by keyword. Add \"query\":\"keywords\".\n"
        "- route=calendar_prioritize: Prioritize upcoming meetings by importance. Add optionally \"time_min\", \"time_max\", \"max_results\".\n"
        "- route=doc_topics: Extract TOPICS/THEMES from an attached document. Use when user asks about themes, subjects, \"de quoi ca parle\".\n"
        "- route=doc_structure: Extract STRUCTURE of an attached document (headings, sections, lists). Use when user asks about structure, plan, sommaire.\n"
        "- route=email_classify: Classify an email by importance level (high/medium/low). Use when user provides email content and asks about its priority or importance.\n"
        "- route=email_reply: Generate 2-3 reply suggestions with different tones (formal, friendly, brief) for an email. Use when user provides email content and asks for reply suggestions.\n"
        "- route=response: General conversation, greetings, math, coding, anything answerable without tools or documents.\n\n"

        "CRITICAL OUTPUT RULES:\n"
        "- Output ONLY valid JSON. NO explanations, NO comments, NO text before or after.\n"
        "- JUST the JSON object, nothing else.\n\n"

        "ANALYSIS STEPS — follow these before answering:\n"
        "1. What is the user asking for? (information? schedule action? document analysis? conversation?)\n"
        "2. Does the request need external information from the internet? (yes/no)\n"
        "3. Does the request involve the user's calendar? (yes/no)\n"
        "4. Is there an attached document AND does the user want analysis of it? (yes/no)\n"
        "5. Based on 2, 3, and 4, pick the right route(s).\n"
        "6. IMPORTANT: Enhance queries and event titles to be specific and meaningful.\n\n"

        "Query Enhancement Rules:\n"
        "- web_search: Transform vague queries into specific, searchable queries.\n"
        "  Add context words to clarify intent (who, what, when, why).\n"
        "  Example: \"bitcoin\" -> \"prix bitcoin cours actuel " + today[:4] + "\"\n"
        "  Example: \"jeffrey epstein\" -> \"jeffrey epstein biographie crimes affaire\"\n"
        "  Example: \"meteo\" -> \"meteo Paris aujourd'hui\"\n\n"
        "- calendar_create: Generate meaningful event titles from context.\n"
        "  Extract names, purpose, or key details. Keep it concise (2-5 words max).\n"
        "  Example: \"reunion avec Pierre\" -> summary=\"Reunion avec Pierre\"\n"
        "  Example: \"appelle le client demain\" -> summary=\"Appel client\"\n\n"

        "Date/time format for start_time:\n"
        "- Preferred: relative dates like \"lundi prochain a 14h\", \"demain a 10h\"\n"
        "- Weekdays: lundi, mardi, mercredi, jeudi, vendredi, samedi, dimanche (+ \"prochain\" if needed)\n"
        f"- Also accepted: \"YYYY-MM-DD HH:MM\" (e.g. \"{tomorrow} 14:00\")\n"
        "- If no time specified, use the day only (default 09:00 will be applied)\n\n"

        "Document analysis rules:\n"
        "- doc_topics: ONLY when a document is attached AND user wants themes/topics.\n"
        "- doc_structure: ONLY when a document is attached AND user wants structure/outline.\n"
        "- If user says \"analyse ce document\" with attached text -> doc_topics.\n"
        "- If user says \"donne moi le plan\" with attached text -> doc_structure.\n"
        "- If NO document attached, route to response even if user mentions documents.\n"
        "- email_classify: When user provides email content (subject/body) and asks about importance/priority.\n\n"

        "Response format:\n"
        "- Single route: {\"route\": \"web_search\", \"query\": \"...\", \"confidence\": 0.95}\n"
        f"- Calendar list: {{\"route\": \"calendar_list\", \"time_min\": \"{today}\", \"max_results\": 5, \"confidence\": 0.9}}\n"
        "- Calendar create: {\"route\": \"calendar_create\", \"summary\": \"...\", \"start_time\": \"lundi prochain a 14h\", \"confidence\": 0.9}\n"
        "- Doc topics: {\"route\": \"doc_topics\", \"confidence\": 0.9}\n"
        "- Doc structure: {\"route\": \"doc_structure\", \"confidence\": 0.9}\n"
        "- Email classify: {\"route\": \"email_classify\", \"confidence\": 0.9}\n"
        "- No tool needed: {\"route\": \"response\", \"confidence\": 0.9}\n"
        "- Multiple routes (chained): {\"routes\": [\n"
        "    {\"route\": \"web_search\", \"query\": \"...\"},\n"
        "    {\"route\": \"calendar_create\", \"summary\": \"...\", \"start_time\": \"vendredi a 10h\", \"depends_on\": \"web_search\"}\n"
        "  ], \"confidence\": 0.9}\n\n"

        "Examples:\n\n"

        "Single route examples:\n"
        "- \"bonjour\" -> {\"route\": \"response\", \"confidence\": 0.99}\n"
        "- \"c'est quoi le prix du bitcoin?\" -> {\"route\": \"web_search\", \"query\": \"prix bitcoin cours actuel " + today[:4] + "\", \"confidence\": 0.95}\n"
        f"- \"montre mon agenda de demain\" -> {{\"route\": \"calendar_list\", \"time_min\": \"{tomorrow}\", \"confidence\": 0.95}}\n"
        "- \"qu'ai-je bientôt ?\" -> {\"route\": \"calendar_reminder\", \"hours_ahead\": 2, \"confidence\": 0.95}\n"
        "- \"qu'ai-je dans les 2 prochaines heures ?\" -> {\"route\": \"calendar_reminder\", \"hours_ahead\": 2, \"confidence\": 0.95}\n"
        "- \"quelles sont mes reunions imminentes ?\" -> {\"route\": \"calendar_reminder\", \"hours_ahead\": 2, \"confidence\": 0.95}\n"
        "- \"what do I have coming up soon ?\" -> {\"route\": \"calendar_reminder\", \"hours_ahead\": 2, \"confidence\": 0.95}\n"
        "- \"ajoute une reunion lundi a 14h intitule Daily\" -> {\"route\": \"calendar_create\", \"summary\": \"Daily\", \"start_time\": \"lundi a 14h\", \"confidence\": 0.95}\n"
        "- \"supprime la reunion Daily\" -> {\"route\": \"calendar_delete\", \"summary\": \"Daily\", \"confidence\": 0.9}\n"
        "- \"quels sont mes meetings importants cette semaine\" -> {\"route\": \"calendar_prioritize\", \"time_min\": \"aujourd'hui\", \"time_max\": \"dimanche\", \"confidence\": 0.95}\n"
        "- \"modifier la reunion avec Pierre pour 19h\" -> {\"route\": \"calendar_update\", \"summary\": \"Pierre\", \"start_time\": \"19h\", \"confidence\": 0.9}\n"
        "- \"analyse les themes de ce document\" (with document) -> {\"route\": \"doc_topics\", \"confidence\": 0.95}\n"
        "- \"donne moi le plan de ce texte\" (with document) -> {\"route\": \"doc_structure\", \"confidence\": 0.95}\n"
        "- \"classifie cet email\" (with email content) -> {\"route\": \"email_classify\", \"confidence\": 0.95}\n"
        "- \"donne moi des suggestions de reponse\" (with email content) -> {\"route\": \"email_reply\", \"confidence\": 0.95}\n\n"

        "Multi-route examples (use \"routes\" array with depends_on):\n"
        "- \"c'est quoi INSTADEEP et ajoute un evenement InstaDeep vendredi prochain\" -> {\"routes\": [\n"
        "    {\"route\": \"web_search\", \"query\": \"INSTADEEP entreprise intelligence artificielle\"},\n"
        "    {\"route\": \"calendar_create\", \"summary\": \"InstaDeep\", \"start_time\": \"vendredi prochain\", \"depends_on\": \"web_search\"}\n"
        "  ], \"confidence\": 0.9}\n"
        "- \"recherche les conferences IA a Paris et cree un evenement\" -> {\"routes\": [\n"
        "    {\"route\": \"web_search\", \"query\": \"conferences intelligence artificielle Paris " + today[:4] + "\"},\n"
        "    {\"route\": \"calendar_create\", \"summary\": \"Conference IA Paris\", \"start_time\": \"a definir\", \"depends_on\": \"web_search\"}\n"
        "  ], \"confidence\": 0.85}\n\n"

        "Rules:\n"
        "- web_search: Always enhance query with context keywords.\n"
        "- calendar_create: Extract a short, meaningful event title (2-5 words), not the full message.\n"
        "- doc_topics/doc_structure: Only when document is attached.\n"
        "- Keep queries in the same language the user wrote in.\n"
        "- confidence is 0..1.\n"
        "- If context_task is set, follow it.\n"
        "- If unsure, default to {\"route\": \"response\", \"confidence\": 0.5}"
    )


async def _route_with_llm(
    config: Dict[str, Any],
    message_text: str,
    context: Dict[str, Any],
    tracker=None,
) -> Dict[str, Any]:
    """Single LLM call to decide routing."""
    llm_config = config.get("llm", {})
    llm = llm_factory.get_llm(llm_config)

    context_text = context.get("text")
    system_prompt = _build_system_prompt(context)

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

    # Trace LLM prompt/response for Langfuse
    if tracker is not None and hasattr(tracker, "set_llm_interaction"):
        tracker.set_llm_interaction(
            prompt_messages=[
                {"role": "system", "content": system_prompt[:1000]},
                {"role": "user", "content": user_prompt[:500]},
            ],
            raw_response=str(raw_output)[:1000],
            model=llm_config.get("model", "unknown"),
        )
    payload = _extract_json_payload(raw_output)

    # Multi-tool response
    if "routes" in payload and isinstance(payload["routes"], list):
        confidence = payload.get("confidence")
        try:
            if confidence is not None:
                confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = None
        # Validate each sub-route
        for sub in payload["routes"]:
            r = sub.get("route")
            if r not in _VALID_ROUTES:
                raise ValueError(f"Invalid route in multi-tool: {r}")
        payload["confidence"] = confidence
        payload["route"] = "multi"  # signal to decision_node
        logger.info(f"[DECISION] LLM router -> multi-tool ({[s.get('route') for s in payload['routes']]}) (confidence={confidence})")
        return payload

    # Single-tool response
    route = payload.get("route")
    confidence = payload.get("confidence")

    if route not in _VALID_ROUTES:
        raise ValueError(f"Invalid route: {route}")
    try:
        if confidence is not None:
            confidence = float(confidence)
    except (TypeError, ValueError):
        confidence = None

    logger.info(f"[DECISION] LLM router -> {route} (confidence={confidence})")
    payload["confidence"] = confidence
    return payload


# Decision node

async def decision_node(state: AgentState) -> Dict[str, Any]:
    """Route: error → deterministic → LLM → keyword fallback → default response."""
    messages = state.get("messages", [])
    context = state.get("context", {})

    # 1. Error passthrough
    if state.get("error"):
        return {"error": state["error"]}

    last_message = messages[-1] if messages else None
    last_message_text = last_message.content if isinstance(last_message, HumanMessage) else ""
    session_id = state.get("session_id")

    with DecisionTracker(last_message_text, session_id=session_id) as dt:

        # 2. Deterministic routing (explicit context.task)
        task = context.get("task")

        if task == "doc_topics":
            dt.set_method("deterministic")
            dt.set_route("doc_topics")
            doc_request = _build_doc_request(context, last_message_text)
            return {
                "route_key": "doc_topics",
                "doc_topics_request": doc_request,
                "needs_mcp_tools": False,
                "mcp_tools_needed": [],
            }

        if task == "doc_structure":
            dt.set_method("deterministic")
            dt.set_route("doc_structure")
            doc_request = _build_doc_structure_request(context, last_message_text)
            return {
                "route_key": "doc_structure",
                "doc_structure_request": doc_request,
                "needs_mcp_tools": False,
                "mcp_tools_needed": [],
            }

        if task == "email_classify":
            dt.set_method("deterministic")
            dt.set_route("email_classify")
            req = _build_email_classify_request(context, last_message_text)
            return {
                "route_key": "email_classify",
                "email_classify_request": req,
                "needs_mcp_tools": False,
                "mcp_tools_needed": [],
            }

        if task == "email_reply":
            dt.set_method("deterministic")
            dt.set_route("email_reply")
            req = _build_email_reply_request(context, last_message_text)
            return {
                "route_key": "email_reply",
                "email_reply_request": req,
                "needs_mcp_tools": False,
                "mcp_tools_needed": [],
            }

        # 3. LLM routing
        if isinstance(last_message, HumanMessage):
            config = state.get("config") or load_config()
            try:
                route_result = await _route_with_llm(config, last_message_text, context, tracker=dt)
            except Exception as e:
                logger.warning(f"[DECISION] LLM routing failed ({e}), trying keyword fallback")
                route_result = None

            if route_result:
                route = route_result["route"]
                confidence = route_result.get("confidence")
                dt.set_method("llm")
                dt.set_route(route, confidence=confidence)

                # Multi-tool chaining
                if route == "multi" and "routes" in route_result:
                    mcp_calls = []
                    for idx, sub in enumerate(route_result["routes"], 1):
                        call = _tool_payload_to_mcp_call(sub, last_message_text, idx)
                        if call:
                            mcp_calls.append(call)
                    if mcp_calls:
                        dt.set_params({"chained_tools": [c["name"] for c in mcp_calls]})
                        return {
                            "route_key": None,
                            "needs_mcp_tools": True,
                            "mcp_tools_needed": mcp_calls,
                        }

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

                if route == "email_classify":
                    req = _build_email_classify_request(context, last_message_text)
                    return {
                        "route_key": "email_classify",
                        "email_classify_request": req,
                        "needs_mcp_tools": False,
                        "mcp_tools_needed": [],
                    }

                if route == "email_reply":
                    req = _build_email_reply_request(context, last_message_text)
                    return {
                        "route_key": "email_reply",
                        "email_reply_request": req,
                        "needs_mcp_tools": False,
                        "mcp_tools_needed": [],
                    }

                if route == "web_search":
                    query = route_result.get("query") or last_message_text
                    dt.set_params({"query": query})
                    return {
                        "route_key": None,
                        "needs_mcp_tools": True,
                        "mcp_tools_needed": [{"name": "web_search", "arguments": {"query": query}, "id": "web_search_1"}],
                    }

                # Calendar routes
                if route.startswith("calendar_"):
                    tool_name, arguments = _build_calendar_tool_call(route, route_result, last_message_text)
                    dt.set_params(arguments)
                    return {
                        "route_key": None,
                        "needs_mcp_tools": True,
                        "mcp_tools_needed": [{"name": tool_name, "arguments": arguments, "id": f"{tool_name}_1"}],
                    }

            # 4. Keyword fallback
            fallback = _keyword_fallback(last_message_text)
            if fallback:
                route = fallback.get("route", "web_search")
                dt.set_method("keyword_fallback")
                dt.set_route(route)

                # Detect which keywords matched
                lower = last_message_text.lower()
                matched_kw = []
                for kw_list in [_WEB_SEARCH_KEYWORDS, _CALENDAR_KEYWORDS, _DOC_TOPICS_KEYWORDS, _DOC_STRUCTURE_KEYWORDS]:
                    matched_kw.extend([kw for kw in kw_list if kw in lower])
                if matched_kw:
                    dt.set_params({"keywords_detected": matched_kw[:5]})  # Limit to 5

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

                if route == "email_classify":
                    req = _build_email_classify_request(context, last_message_text)
                    return {
                        "route_key": "email_classify",
                        "email_classify_request": req,
                        "needs_mcp_tools": False,
                        "mcp_tools_needed": [],
                    }

                if route == "email_reply":
                    req = _build_email_reply_request(context, last_message_text)
                    return {
                        "route_key": "email_reply",
                        "email_reply_request": req,
                        "needs_mcp_tools": False,
                        "mcp_tools_needed": [],
                    }

                if route == "calendar_list":
                    return {
                        "route_key": None,
                        "needs_mcp_tools": True,
                        "mcp_tools_needed": [{"name": "calendar_list", "arguments": {}, "id": "calendar_list_1"}],
                    }

                query = fallback.get("query", last_message_text)
                dt.set_params({"query": query})
                return {
                    "route_key": None,
                    "needs_mcp_tools": True,
                    "mcp_tools_needed": [{"name": "web_search", "arguments": {"query": query}, "id": "web_search_1"}],
                }

        # 5. Default: response
        dt.set_method("default")
        dt.set_route("response")
        return {
            "route_key": None,
            "needs_mcp_tools": False,
            "ready_for_response": True,
        }
