import json
import os
from typing import Any, Dict, List
from unittest import result

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.utils import llm_factory
from app.utils.logger import get_logger
from app.utils.state import AgentState
from config import load_config

logger = get_logger(__name__)


def _coerce_top_k(value: Any, default: int = 8) -> int:
    try:
        top_k = int(value)
    except (TypeError, ValueError):
        return default
    return max(1, min(top_k, 50))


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


def _normalize_payload(payload: Dict[str, Any], top_k: int, mode: str, document_id: Any) -> Dict[str, Any]:
    topics_raw = payload.get("topics")
    if not isinstance(topics_raw, list):
        raise ValueError("Invalid topics payload")

    topics: List[Dict[str, Any]] = []
    for topic in topics_raw:
        if not isinstance(topic, dict):
            continue
        label = topic.get("label")
        score = topic.get("score")
        if not isinstance(label, str) or not label.strip():
            continue
        try:
            score_float = float(score)
        except (TypeError, ValueError):
            continue
        score_float = max(0.0, min(1.0, score_float))
        topics.append({"label": label.strip(), "score": score_float})
        if len(topics) >= top_k:
            break

    if not topics:
        raise ValueError("No valid topics")

    final_document_id = document_id if isinstance(document_id, str) and document_id else None
    return {
        "topics": topics,
        "documentId": final_document_id,
        "mode": str(mode),
    }


def _preview_text(value: Any, limit: int = 1000) -> str:
    text = str(value)
    if len(text) > limit:
        return f"{text[:limit]}...(truncated)"
    return text


def _fix_mojibake(text: str) -> str:
    """
    Best-effort fix for common UTF-8 mojibake (e.g., 'Ã©' -> 'é').
    If decoding fails, return original text unchanged.
    """
    if not text or "Ã" not in text:
        return text
    try:
        return text.encode("latin1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


async def doc_topics_node(state: AgentState) -> Dict[str, Any]:
    """Detect document topics using configured LLM and persist result in state."""
    messages = state.get("messages", [])
    context = state.get("context") or {}
    config = state.get("config") or load_config()
    request = dict(state.get("doc_topics_request") or {})
    task_is_doc_topics = context.get("task") == "doc_topics"

    context_text = context.get("text")
    request_text = request.get("text")
    text = None

    # Always prioritize context.text when present (tasked and non-tasked doc flows).
    if isinstance(context_text, str) and context_text.strip():
        text = context_text.strip()
    elif isinstance(request_text, str) and request_text.strip():
        text = request_text.strip()

    if not text and messages:
        last_message = messages[-1]
        if isinstance(last_message, HumanMessage) and isinstance(last_message.content, str):
            text = last_message.content.strip()

    if task_is_doc_topics:
        top_k = _coerce_top_k(context.get("topK", request.get("topK", 8)))
        language = context.get("language", request.get("language", "auto"))
        mode = context.get("mode", request.get("mode", "fast"))
        document_id = context.get("documentId", request.get("documentId"))
    else:
        top_k = _coerce_top_k(request.get("topK", context.get("topK", 8)))
        language = request.get("language", context.get("language", "auto"))
        mode = request.get("mode", context.get("mode", "fast"))
        document_id = request.get("documentId", context.get("documentId"))

    request["text"] = text
    request["topK"] = top_k
    request["language"] = language
    request["mode"] = mode
    request["documentId"] = document_id

    if not isinstance(text, str) or not text.strip():
        return {
            "messages": messages,
            "error": "Document topic detection requires non-empty text",
            "route_key": None,
            "doc_topics_request": request,
        }

    llm_config = config.get("llm", {})
    provider = llm_config.get("provider")
    model = llm_config.get("model")
    base_url = llm_config.get("base_url")
    raw_model_output = None

    try:
        llm = llm_factory.get_llm(llm_config)

        system_prompt = (
            "You extract TOPICS from the DOCUMENT.\n"
            "Return STRICT JSON ONLY. No markdown. No explanations.\n"
            "Schema exactly: {\"topics\":[{\"label\":\"string\",\"score\":0.0}],\"documentId\":null,\"mode\":\"string\"}\n"
            "Rules:\n"
            "- Topics MUST come from the document content, not from the user instruction.\n"
            "- Never output generic instruction words like: analyse, document, topics, donne, important.\n"
            "- Labels must be short domain topics (2-4 words max), in the requested language.\n"
            "- Return at most topK topics.\n"
            "- score is 0..1.\n"
            "- No extra keys."
        )

        user_prompt = (
            f"topK: {top_k}\n"
            f"language: {language}\n"
            f"mode: {mode}\n"
            f"documentId: {document_id}\n"
            "document:\n"
            f"{text}"
        )
        
        logger.info("DOC_TOPICS_INPUT_TEXT_PREVIEW=%s", text[:120].replace("\n"," "))
        logger.info("DOC_TOPICS_USER_PROMPT_PREVIEW=%s", user_prompt[:200].replace("\n"," "))

        model_response = await llm.ainvoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
        )
        raw_model_output = getattr(model_response, "content", model_response)
        raw_payload = _extract_json_payload(raw_model_output)
        result = _normalize_payload(raw_payload, top_k=top_k, mode=str(mode), document_id=document_id)
        banned = {"analyse","document","topics","donne","important","importants","ce","le","et","les","sur"}
        cleaned_topics = []
        for topic in result["topics"]:
            label = topic.get("label")
            score = topic.get("score")
            if not isinstance(label, str) or not label.strip():
                continue
            if label.lower() in banned:
                continue
            try:
                score_float = float(score)
            except (TypeError, ValueError):
                continue
            label = _fix_mojibake(label.strip())
            cleaned_topics.append({"label": label, "score": score_float})
        result["topics"] = cleaned_topics[:top_k]
        if not result["topics"]:
            raise ValueError("No valid topics")

        response_text = json.dumps(result, ensure_ascii=False)
        return {
            "messages": messages + [AIMessage(content=response_text)],
            "tool_result": result,
            "doc_topics_result": result,
            "doc_topics_request": request,
            "response": response_text,
            "route_key": None,
        }
    except Exception as e:
        raw_output_preview = _preview_text(raw_model_output) if raw_model_output is not None else None
        logger.exception(
            "Document topic detection failed (provider=%s model=%s base_url=%s raw_output=%s)",
            provider,
            model,
            base_url,
            raw_output_preview,
        )
        error_message = "Document topic detection failed"
        if os.getenv("DEBUG") == "1":
            error_message = f"Document topic detection failed: {e}"
        return {
            "messages": messages,
            "error": error_message,
            "route_key": None,
            "doc_topics_request": request,
        }
