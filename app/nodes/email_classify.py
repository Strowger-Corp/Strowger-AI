import json
import os
from typing import Any, Dict, List

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.utils import llm_factory
from app.utils.logger import get_logger
from app.utils.observability import observe_node
from app.utils.state import AgentState
from app.services.mcp import tools as mcp_tools
from config import load_config

logger = get_logger(__name__)

_VALID_IMPORTANCE = {"high", "medium", "low"}
_VALID_CATEGORIES = {
    "urgent", "action_required", "meeting", "informational",
    "newsletter", "automated", "personal", "other",
}


def _extract_json_payload(content: Any) -> Dict[str, Any]:
    if isinstance(content, list):
        parts: List[str] = []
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


def _normalize_result(payload: Dict[str, Any]) -> Dict[str, Any]:
    importance = str(payload.get("importance", "medium")).lower()
    if importance not in _VALID_IMPORTANCE:
        importance = "medium"

    try:
        score = float(payload.get("score", 0.5))
        score = max(0.0, min(1.0, score))
    except (TypeError, ValueError):
        score = 0.5

    reasoning = str(payload.get("reasoning", ""))[:500]

    category = str(payload.get("category", "other")).lower()
    if category not in _VALID_CATEGORIES:
        category = "other"

    return {
        "importance": importance,
        "score": score,
        "reasoning": reasoning,
        "category": category,
    }


def _preview_text(value: Any, limit: int = 800) -> str:
    text = str(value)
    if len(text) > limit:
        return f"{text[:limit]}...(truncated)"
    return text


@observe_node("email_classify")
async def email_classify_node(state: AgentState) -> Dict[str, Any]:
    """Classify an email by importance level using configured LLM."""
    messages = state.get("messages", [])
    context = state.get("context") or {}
    config = state.get("config") or load_config()
    request = dict(state.get("email_classify_request") or {})

    # Extract email fields — context takes priority over request
    subject = context.get("subject", request.get("subject", ""))
    body = context.get("body", "") or context.get("text", "") or request.get("body", "")
    sender = context.get("sender", request.get("sender", ""))
    recipients = context.get("recipients", request.get("recipients", []))
    user_id = context.get("user_id", request.get("user_id"))

    # Fallback to last message if no body
    if not body and messages:
        last_message = messages[-1]
        if isinstance(last_message, HumanMessage) and isinstance(last_message.content, str):
            body = last_message.content.strip()

    # Persist extracted fields in request
    request["subject"] = subject
    request["body"] = body
    request["sender"] = sender
    request["recipients"] = recipients
    request["user_id"] = user_id

    # Validate
    if not subject.strip() and not body.strip():
        return {
            "messages": messages,
            "error": "Email classification requires non-empty subject or body",
            "route_key": None,
            "email_classify_request": request,
        }

    # Fetch user preferences if user_id provided
    preferences_summary = ""
    if user_id:
        try:
            preferences = mcp_tools.fetch_preferences(user_id)
            if preferences:
                pref_items = [f"{p.get('key', '')}: {p.get('value', '')}" for p in preferences[:5]]
                preferences_summary = "; ".join(pref_items)
        except Exception as e:
            logger.warning(f"Could not fetch preferences for {user_id}: {e}")

    llm_config = config.get("llm", {})
    raw_model_output = None

    try:
        llm = llm_factory.get_llm(llm_config)

        system_prompt = (
            "You classify emails by IMPORTANCE level.\n"
            "Return STRICT JSON ONLY. No markdown. No explanations.\n"
            'Schema: {"importance": "high|medium|low", "score": 0.0, "reasoning": "string", "category": "string"}\n'
            "Rules:\n"
            '- importance: "high" (urgent/action required), "medium" (informational/FYI), "low" (newsletter/spam/auto)\n'
            "- score: 0.0 to 1.0 (1.0 = most important)\n"
            "- reasoning: 1 sentence explaining the classification\n"
            '- category: one of "urgent", "action_required", "meeting", "informational", "newsletter", "automated", "personal", "other"\n'
            "- Consider: sender, subject keywords, urgency words, action verbs, recipient count\n"
            "- No extra keys."
        )

        user_prompt = (
            f"subject: {subject}\n"
            f"sender: {sender}\n"
            f"recipients_count: {len(recipients)}\n"
            f"body:\n{body[:2000]}\n"
        )
        if preferences_summary:
            user_prompt += f"user_preferences: {preferences_summary}\n"

        logger.info("EMAIL_CLASSIFY_SUBJECT=%s", subject[:120])
        logger.info("EMAIL_CLASSIFY_SENDER=%s", sender[:120])

        model_response = await llm.ainvoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
        )

        raw_model_output = getattr(model_response, "content", model_response)
        raw_payload = _extract_json_payload(raw_model_output)
        result = _normalize_result(raw_payload)

        response_text = json.dumps(result, ensure_ascii=False)
        return {
            "messages": messages + [AIMessage(content=response_text)],
            "email_classify_result": result,
            "email_classify_request": request,
            "response": response_text,
            "route_key": None,
        }

    except Exception as e:
        raw_output_preview = _preview_text(raw_model_output) if raw_model_output is not None else None
        logger.exception(
            "Email classification failed (raw_output=%s)",
            raw_output_preview,
        )

        # Fallback: return medium importance
        fallback_result = {
            "importance": "medium",
            "score": 0.5,
            "reasoning": "Classification failed — defaulting to medium importance",
            "category": "other",
        }
        fallback_text = json.dumps(fallback_result, ensure_ascii=False)

        if os.getenv("DEBUG") == "1":
            return {
                "messages": messages,
                "error": f"Email classification failed: {e}",
                "route_key": None,
                "email_classify_request": request,
            }

        return {
            "messages": messages + [AIMessage(content=fallback_text)],
            "email_classify_result": fallback_result,
            "email_classify_request": request,
            "response": fallback_text,
            "route_key": None,
        }
