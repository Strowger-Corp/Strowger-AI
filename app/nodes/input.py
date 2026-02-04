from typing import Dict, Any
from langchain_core.messages import HumanMessage
from app.utils.state import AgentState

async def process_input_node(state: AgentState) -> Dict[str, Any]:
    """
    Simple example: Just clean the input message
    """
    messages = state.get("messages", [])
    
    if not messages:
        return {"error": "No messages"}
    
    last_message = messages[-1]
    
    if isinstance(last_message, HumanMessage):
        # Simple: just strip whitespace
        cleaned = last_message.content.strip()
        return {
            "messages": [HumanMessage(content=cleaned)]
        }
    
    return state
