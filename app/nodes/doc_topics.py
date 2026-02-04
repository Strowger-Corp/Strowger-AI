import json
from typing import Any, Dict

from langchain_core.messages import AIMessage, HumanMessage

from app.integrations.public_api_client import PublicApiClient
from app.utils.logger import get_logger
from app.utils.state import AgentState
from config import load_config

logger = get_logger(__name__)


async def doc_topics_node(state: AgentState) -> Dict[str, Any]:
    """Call public-api topic detection and persist result in state."""
    messages = state.get("messages", [])
    config = state.get("config") or load_config()

    public_api_client = state.get("public_api_client")
    if public_api_client is None:
        public_api_cfg = config.get("public_api", {})
        public_api_client = PublicApiClient(
            base_url=public_api_cfg.get("base_url", "http://localhost:3001"),
            api_key=public_api_cfg.get("api_key"),
            timeout_s=float(public_api_cfg.get("timeout_s", 8)),
        )

    request = state.get("doc_topics_request") or {}
    text = request.get("text")

    if not text and messages:
        last_message = messages[-1]
        if isinstance(last_message, HumanMessage):
            text = last_message.content

    if not isinstance(text, str) or not text.strip():
        return {
            "messages": messages,
            "error": "Document topic detection requires non-empty text",
            "needs_doc_topics": False,
            "route_key": None,
        }

    try:
        result = await public_api_client.detect_topics(
            text=text,
            topK=request.get("topK", 8),
            language=request.get("language", "auto"),
            mode=request.get("mode", "fast"),
            documentId=request.get("documentId"),
        )

        response_text = json.dumps(result, ensure_ascii=False)
        return {
            "messages": messages + [AIMessage(content=response_text)],
            "tool_result": result,
            "doc_topics_result": result,
            "response": response_text,
            "needs_doc_topics": False,
            "route_key": None,
            "public_api_client": public_api_client,
        }
    except Exception:
        logger.error("Document topic detection failed")
        return {
            "messages": messages,
            "error": "Document topic detection failed",
            "needs_doc_topics": False,
            "route_key": None,
        }
