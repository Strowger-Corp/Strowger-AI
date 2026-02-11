from typing import Dict, Any
from langchain_core.messages import HumanMessage
from app.utils.state import AgentState
from app.utils.observability import observe_node


@observe_node("process_input")
async def process_input_node(state: AgentState) -> Dict[str, Any]:
    """Clean the input message."""
    messages = state.get("messages", [])
    
    if not messages:
        return {"error": "No messages"}
    
    last_message = messages[-1]
    
    if isinstance(last_message, HumanMessage):
        # Strip whitespace
        cleaned = last_message.content.strip()
        return {
            "messages": [HumanMessage(content=cleaned)]
        }
    
    return state
