import json
from typing import Any, Dict, List

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.utils import llm_factory
from app.utils.logger import get_logger
from app.utils.observability import observe_node
from app.utils.state import AgentState
from app.core.recommender import (
    PersonalHistoryRecommender,
    prepare_unified_memory,
    apply_preference_bias,
)
from app.services.mcp import tools as mcp_tools
from config import load_config

logger = get_logger(__name__)


def _coerce_top_k(value: Any, default: int = 5) -> int:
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


def _extract_keywords_from_topics(doc_topics_result: Dict[str, Any]) -> str:
    topics = doc_topics_result.get("topics", [])
    labels = []
    for topic in topics:
        label = topic.get("label")
        if isinstance(label, str) and label.strip():
            labels.append(label.strip())
    return " ".join(labels[:5])


@observe_node("doc_recommend")
async def doc_recommend_node(state: AgentState) -> Dict[str, Any]:
    """Find similar/related documents using the recommendation pipeline."""
    messages = state.get("messages", [])
    context = state.get("context") or {}
    config = state.get("config") or load_config()
    request = dict(state.get("doc_recommend_request") or {})

    # --- 1. Extract text ---
    context_text = context.get("text")
    request_text = request.get("text")
    text = None

    if isinstance(context_text, str) and context_text.strip():
        text = context_text.strip()
    elif isinstance(request_text, str) and request_text.strip():
        text = request_text.strip()

    if not text and messages:
        last_message = messages[-1]
        if isinstance(last_message, HumanMessage) and isinstance(last_message.content, str):
            text = last_message.content.strip()

    # --- 2. Extract parameters ---
    task_is_doc_recommend = context.get("task") == "doc_recommend"
    if task_is_doc_recommend:
        top_k = _coerce_top_k(context.get("top_k", request.get("top_k", 5)))
        user_id = context.get("user_id", request.get("user_id"))
        use_topics = context.get("use_topics", request.get("use_topics", True))
    else:
        top_k = _coerce_top_k(request.get("top_k", context.get("top_k", 5)))
        user_id = request.get("user_id", context.get("user_id"))
        use_topics = request.get("use_topics", context.get("use_topics", True))

    request["text"] = text
    request["top_k"] = top_k
    request["user_id"] = user_id
    request["use_topics"] = use_topics

    # --- 3. Validate text ---
    if not isinstance(text, str) or not text.strip():
        return {
            "messages": messages,
            "error": "Doc recommendation requires non-empty text",
            "route_key": None,
            "doc_recommend_request": request,
        }

    # --- 4. Determine query ---
    doc_topics_result = state.get("doc_topics_result")
    query = None
    source = None

    if use_topics and isinstance(doc_topics_result, dict) and doc_topics_result.get("topics"):
        query = _extract_keywords_from_topics(doc_topics_result)
        source = "doc_topics_result"
        logger.info("DOC_RECOMMEND using topics as query: %s", query)

    if not query:
        try:
            llm_config = config.get("llm", {})
            llm = llm_factory.get_llm(llm_config)

            system_prompt = (
                "Extract 3 to 5 keywords from the following text.\n"
                "Return STRICT JSON ONLY. No markdown. No explanations.\n"
                'Schema exactly: {"keywords": ["string", "string", ...]}\n'
                "Rules:\n"
                "- Keywords must be short (1-3 words max).\n"
                "- Keywords must represent the main topics/themes of the text.\n"
                "- No generic words like 'document', 'text', 'analysis'.\n"
                "- No extra keys."
            )
            user_prompt = f"text:\n{text[:2000]}"

            model_response = await llm.ainvoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ])
            raw_output = getattr(model_response, "content", model_response)
            payload = _extract_json_payload(raw_output)
            keywords = payload.get("keywords", [])
            if isinstance(keywords, list):
                query = " ".join(str(k).strip() for k in keywords[:5] if str(k).strip())
            source = "llm_keywords"
            logger.info("DOC_RECOMMEND LLM extracted keywords: %s", query)
        except Exception as e:
            logger.exception("DOC_RECOMMEND keyword extraction failed: %s", e)
            query = text[:200]
            source = "text_fallback"

    if not query:
        query = text[:200]
        source = "text_fallback"

    # --- 5. Fetch notes & preferences ---
    notes = []
    preferences = []
    if user_id:
        try:
            notes = mcp_tools.fetch_notes(user_id)
        except Exception as e:
            logger.warning("DOC_RECOMMEND fetch_notes failed: %s", e)
        try:
            preferences = mcp_tools.fetch_preferences(user_id)
        except Exception as e:
            logger.warning("DOC_RECOMMEND fetch_preferences failed: %s", e)

    # --- 6. Build unified memory & recommend ---
    unified_memory = prepare_unified_memory([], notes)
    recommender = PersonalHistoryRecommender(unified_memory)
    recs = recommender.recommend(query, top_k=top_k * 2)

    # --- 7. Apply preference bias ---
    recs = apply_preference_bias(recs, preferences)

    # --- 8. Sort & trim ---
    recs.sort(key=lambda x: x.get("_score", 0), reverse=True)
    final_recs = recs[:top_k]

    # --- 9. Build result ---
    recommendations = []
    for rec in final_recs:
        recommendations.append({
            "text": rec.get("text", ""),
            "score": rec.get("_score", 0.0),
            "type": rec.get("type", "unknown"),
            "tags": rec.get("tags", []),
        })

    result = {
        "recommendations": recommendations,
        "query_used": query,
        "source": source,
    }

    response_text = json.dumps(result, ensure_ascii=False)
    return {
        "messages": messages + [AIMessage(content=response_text)],
        "tool_result": result,
        "doc_recommend_result": result,
        "doc_recommend_request": request,
        "response": response_text,
        "route_key": None,
    }
