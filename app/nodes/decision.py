from typing import Dict, Any
from langchain_core.messages import HumanMessage
from app.utils.state import AgentState

async def decision_node(state: AgentState) -> Dict[str, Any]:
    """
    Simple routing:
    - If message looks document/topic-related, route to doc_topics node
    - If message contains "weather", use weather MCP tool
    - Otherwise, generate response
    """
    messages = state.get("messages", [])
    context = state.get("context", {})
    
    if state.get("error"):
        return {"error": state["error"]}
    
    last_message = messages[-1] if messages else None
    last_message_text = last_message.content if isinstance(last_message, HumanMessage) else ""

    # Deterministic routing from explicit context task has priority.
    if context.get("task") == "doc_topics":
        doc_text = context.get("text", "")
        doc_request = {
            "text": doc_text,
            "topK": context.get("topK", 8),
            "language": context.get("language", "auto"),
            "mode": context.get("mode", "fast"),
        }
        if context.get("documentId"):
            doc_request["documentId"] = context["documentId"]

        return {
            "route_key": "doc_topics",
            "doc_topics_request": doc_request,
            "needs_mcp_tools": False,
            "mcp_tools_needed": [],
        }
    
    if isinstance(last_message, HumanMessage):
        message_text = last_message_text.lower()

        topic_keywords = ["document", "doc", "topic", "thème", "analyse"]
        if any(keyword in message_text for keyword in topic_keywords):
            doc_request = {
                "text": last_message_text or context.get("text", ""),
                "topK": context.get("topK", 8),
                "language": context.get("language", "auto"),
                "mode": context.get("mode", "fast")
            }
            if context.get("documentId"):
                doc_request["documentId"] = context["documentId"]

            return {
                "route_key": "doc_topics",
                "doc_topics_request": doc_request,
                "needs_mcp_tools": False,
                "mcp_tools_needed": []
            }

        # Simple check: if "weather" in message, use tool
        if "weather" in message_text:
            return {
                "route_key": None,
                "needs_mcp_tools": True,
                "mcp_tools_needed": [{"name": "weather", "arguments": {}, "id": "1"}]
            }
    
    # Otherwise, generate response
    return {
        "route_key": None,
        "needs_mcp_tools": False,
        "ready_for_response": True
}
