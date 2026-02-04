from typing import Dict, Any
from langchain_core.messages import AIMessage
from app.utils.state import AgentState
from app.utils.logger import get_logger
from app.utils.llm_factory import get_llm

logger = get_logger(__name__)

async def response_node(state: AgentState) -> Dict[str, Any]:
    """
    Simple example: Generate response using LLM
    """
    messages = state.get("messages", [])
    context = state.get("context", {})
    
    if not messages:
        return {
            "messages": [AIMessage(content="No messages to process")],
            "error": "Empty message history"
        }
    
    # Get LLM config
    llm_config = context.get("llm", {})
    llm = get_llm(llm_config)
    
    try:
        # Call LLM with messages
        response = await llm.ainvoke(messages)
        
        if isinstance(response, AIMessage):
            return {
                "messages": messages + [response],
                "response": response.content
            }
        else:
            return {
                "messages": messages + [AIMessage(content=str(response))],
                "response": str(response)
            }
    except Exception as e:
        logger.error(f"Response error: {e}")
        return {
            "error": str(e),
            "messages": messages + [AIMessage(content=f"Error: {str(e)}")]
        }
