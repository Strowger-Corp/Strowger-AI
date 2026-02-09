from typing import Dict, Any
from langchain_core.messages import AIMessage
from app.utils.state import AgentState
from app.utils.logger import get_logger
from app.utils.llm_factory import get_llm
from config import load_config

logger = get_logger(__name__)

async def response_node(state: AgentState) -> Dict[str, Any]:
    """
    Simple example: Generate response using LLM
    """
    messages = state.get("messages", [])
    
    if not messages:
        return {
            "messages": [AIMessage(content="No messages to process")],
            "error": "Empty message history"
        }
    
    # Get LLM config from app config (not request context)
    config = state.get("config") or load_config()
    llm_config = config.get("llm", {})
    provider = str(llm_config.get("provider", "openai")).lower()
    if provider != "ollama" and not llm_config.get("api_key"):
        return {"error": "Missing LLM_API_KEY in configuration"}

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
