from typing import Dict, Any
from langchain_core.messages import HumanMessage
from app.utils.state import AgentState

async def decision_node(state: AgentState) -> Dict[str, Any]:
    """
    Simple example: If message contains "weather", use MCP tool
    Otherwise, generate response
    """
    messages = state.get("messages", [])
    
    if state.get("error"):
        return {"error": state["error"]}
    
    last_message = messages[-1] if messages else None
    
    if isinstance(last_message, HumanMessage):
        message_text = last_message.content.lower()
        
        # Simple check: if "weather" in message, use tool
        if "weather" in message_text:
            return {
                "needs_mcp_tools": True,
                "mcp_tools_needed": [{"name": "weather", "arguments": {}, "id": "1"}]
            }
    
    # Otherwise, generate response
    return {
        "needs_mcp_tools": False,
        "ready_for_response": True
}
