import json
import os
from typing import Any, Dict, List, Optional

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.utils import llm_factory
from app.utils.logger import get_logger
from app.utils.observability import observe_node
from app.utils.state import AgentState
from app.services.mcp import tools as mcp_tools
from config import load_config

logger = get_logger(__name__)

_VALID_TONES = {"formal", "friendly", "brief"}


def _extract_json_payload(content: Any) -> Dict[str, Any]:
    """Extract JSON from LLM response (handles list/dict/string content)."""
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


def _normalize_reply(reply: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and normalize a single reply."""
    tone = str(reply.get("tone", "formal")).lower()
    if tone not in _VALID_TONES:
        tone = "formal"

    return {
        "tone": tone,
        "subject": str(reply.get("subject", ""))[:200],
        "body": str(reply.get("body", ""))[:2000],
        "reasoning": str(reply.get("reasoning", ""))[:500],
    }


def _normalize_result(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and normalize the full reply suggestion result."""
    replies = payload.get("replies", [])
    if not isinstance(replies, list):
        replies = [replies] if replies else []

    normalized_replies = [_normalize_reply(r) for r in replies]

    return {
        "replies": normalized_replies[:3],  # Max 3 replies
        "email_id": str(payload.get("email_id", ""))[:100],
        "classification": str(payload.get("classification", "medium")).lower(),
    }


def _preview_text(value: Any, limit: int = 800) -> str:
    text = str(value)
    if len(text) > limit:
        return f"{text[:limit]}...(truncated)"
    return text


@observe_node("email_reply")
async def email_reply_node(state: AgentState) -> Dict[str, Any]:
    """Generate reply suggestions for an email using tone variants."""
    messages = state.get("messages", [])
    context = state.get("context") or {}
    config = state.get("config") or load_config()
    request = dict(state.get("email_reply_request") or {})

    # Extract email fields
    subject = context.get("subject", request.get("subject", ""))
    body = context.get("body", "") or context.get("text", "") or request.get("body", "")
    sender = context.get("sender", request.get("sender", ""))
    recipients = context.get("recipients", request.get("recipients", []))
    user_id = context.get("user_id", request.get("user_id"))
    email_id = context.get("email_id", request.get("email_id"))

    # Fallback to last message if no body
    if not body and messages:
        last_message = messages[-1]
        if isinstance(last_message, HumanMessage) and isinstance(last_message.content, str):
            body = last_message.content.strip()

    # Persist extracted fields
    request["subject"] = subject
    request["body"] = body
    request["sender"] = sender
    request["recipients"] = recipients
    request["user_id"] = user_id
    request["email_id"] = email_id

    # Validate
    if not subject.strip() and not body.strip():
        return {
            "messages": messages,
            "error": "Email reply requires non-empty subject or body",
            "route_key": None,
            "email_reply_request": request,
        }

    # Reuse classification if available
    classification_result = state.get("email_classify_result") or {}
    classification = classification_result.get("importance", "medium")
    category = classification_result.get("category", "other")

    # Fetch user preferences and notes for personalization
    preferences_summary = ""
    notes_summary = ""
    if user_id:
        try:
            preferences = mcp_tools.fetch_preferences(user_id)
            if preferences:
                pref_items = [f"{p.get('key', '')}: {p.get('value', '')}" for p in preferences[:5]]
                preferences_summary = "; ".join(pref_items)
        except Exception as e:
            logger.warning(f"Could not fetch preferences for {user_id}: {e}")

        try:
            notes = mcp_tools.fetch_notes(user_id)
            if notes:
                # Take first 2 notes as context
                note_snippets = [str(n.get("content", ""))[:200] for n in notes[:2]]
                notes_summary = " | ".join(note_snippets)
        except Exception as e:
            logger.warning(f"Could not fetch notes for {user_id}: {e}")

    llm_config = config.get("llm", {})
    raw_model_output = None

    try:
        llm = llm_factory.get_llm(llm_config)

        system_prompt = (
            "You generate email reply suggestions with different tones.\n"
            "Return STRICT JSON ONLY. No markdown. No explanations.\n"
            'Schema: {"replies": [{"tone": "formal|friendly|brief", "subject": "string", "body": "string", "reasoning": "string"}, ...], "email_id": "string", "classification": "high|medium|low"}\n'
            "Rules:\n"
            '- replies: EXACTLY 3 suggestions (formal, friendly, brief)\n'
            "- tone 'formal': professional, comprehensive (150-300 words)\n"
            "- tone 'friendly': warm, collaborative (100-200 words)\n"
            "- tone 'brief': concise, direct (30-80 words)\n"
            "- subject: Reply subject line starting with 'Re: ' (keep it concise)\n"
            "- body: Email body text appropriate for the tone\n"
            "- reasoning: 1 sentence explaining the tone choice\n"
            "- classification: inferred or inherited from input (high/medium/low)\n"
            "- No extra keys.\n"
            "- All replies should address the original sender appropriately.\n"
            "- Use the same language as the original email."
        )

        user_prompt = (
            f"original_subject: {subject}\n"
            f"original_sender: {sender}\n"
            f"recipients_count: {len(recipients)}\n"
            f"classification: {classification}\n"
            f"category: {category}\n"
            f"original_body:\n{body[:2000]}\n"
        )
        if preferences_summary:
            user_prompt += f"user_preferences: {preferences_summary}\n"
        if notes_summary:
            user_prompt += f"user_notes_context: {notes_summary}\n"

        logger.info("EMAIL_REPLY_SUBJECT=%s", subject[:120])
        logger.info("EMAIL_REPLY_SENDER=%s", sender[:120])
        logger.info("EMAIL_REPLY_CLASSIFICATION=%s", classification)

        model_response = await llm.ainvoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
        )

        raw_model_output = getattr(model_response, "content", model_response)
        raw_payload = _extract_json_payload(raw_model_output)
        result = _normalize_result(raw_payload)
        result["uses_fallback"] = False

        # Save suggested replies as Gmail drafts via MCP
        draft_ids = []
        if user_id and email_id:
            for reply in result.get("replies", []):
                try:
                    draft = await mcp_tools.gmail_save_draft(
                        user_id=user_id,
                        email_id=email_id,
                        subject=reply.get("subject", ""),
                        body=reply.get("body", ""),
                        tone=reply.get("tone", "formal"),
                        recipients=recipients
                    )
                    draft_ids.append(draft.get("id", ""))
                    logger.info(f"EMAIL_REPLY_DRAFT_SAVED tone={reply.get('tone')} draft_id={draft.get('id')}")
                except Exception as e:
                    logger.warning(f"Could not save draft for tone {reply.get('tone')}: {e}")
                    continue

        result["draft_ids"] = draft_ids
        result["draft_count"] = len(draft_ids)

        response_text = json.dumps(result, ensure_ascii=False)
        return {
            "messages": messages + [AIMessage(content=response_text)],
            "email_reply_result": result,
            "email_reply_request": request,
            "response": response_text,
            "route_key": None,
        }

    except Exception as e:
        raw_output_preview = _preview_text(raw_model_output) if raw_model_output is not None else None
        logger.exception(
            "Email reply generation failed (raw_output=%s)",
            raw_output_preview,
        )

        # Fallback: return generic replies
        fallback_result = {
            "replies": [
                {
                    "tone": "formal",
                    "subject": f"Re: {subject}",
                    "body": "Thank you for your email. I will review this and get back to you shortly.",
                    "reasoning": "Standard professional response",
                },
                {
                    "tone": "friendly",
                    "subject": f"Re: {subject}",
                    "body": "Thanks for reaching out! I appreciate the info and will respond soon.",
                    "reasoning": "Warm acknowledgment",
                },
                {
                    "tone": "brief",
                    "subject": f"Re: {subject}",
                    "body": "Noted. Will follow up soon.",
                    "reasoning": "Quick acknowledgment",
                },
            ],
            "email_id": email_id or "",
            "classification": classification,
            "uses_fallback": True,
        }
        fallback_text = json.dumps(fallback_result, ensure_ascii=False)

        if os.getenv("DEBUG") == "1":
            return {
                "messages": messages,
                "error": f"Email reply generation failed: {e}",
                "route_key": None,
                "email_reply_request": request,
            }

        return {
            "messages": messages + [AIMessage(content=fallback_text)],
            "email_reply_result": fallback_result,
            "email_reply_request": request,
            "response": fallback_text,
            "route_key": None,
        }
