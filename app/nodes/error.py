from typing import Dict, Any
from langchain_core.messages import AIMessage
from app.utils.state import AgentState
from app.utils.logger import get_logger
from app.utils.observability import observe_node

logger = get_logger(__name__)


@observe_node("error_handler")
async def error_handler_node(state: AgentState) -> Dict[str, Any]:
    """Handle errors and return user-friendly message."""
    error = state.get("error")
    messages = state.get("messages", [])
    
    if not error:
        return state
    
    logger.error(f"Error: {error}")
    
    error_message = AIMessage(content=f"Sorry, an error occurred: {error}")
    
    return {
        "messages": messages + [error_message],
        "error": None,
        "response": error_message.content
    }
