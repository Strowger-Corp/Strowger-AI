import datetime
from typing import Dict, Any
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from app.utils.state import AgentState
from app.utils.logger import get_logger
from app.utils.llm_factory import get_llm
from config import load_config

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# System prompt template
# ---------------------------------------------------------------------------
_SYSTEM_BASE = """\
You are a helpful AI assistant. Today's date is {today}.
Answer in the same language the user originally wrote in.
Be concise and accurate."""

_SYSTEM_WITH_RESULTS = _SYSTEM_BASE + """

IMPORTANT: Search results have been retrieved for the user's query and are shown below.
You MUST use these results to answer. Do not ignore them.
Do not say you cannot access the internet — the results are already provided.

--- search results start ---
{results}
--- search results end ---"""


def _prepare_messages(messages: list) -> list:
    """Separate ToolMessages out of the chain and build a clean message list.

    Returns:
        [SystemMessage(date + optional search results), ...remaining non-Tool messages]

    Gemini silently drops ToolMessage when there is no preceding AIMessage
    with tool_calls.  This function extracts the tool-result text and injects
    it into the SystemMessage so the LLM actually sees it.
    """
    today = datetime.date.today().isoformat()
    tool_results: list[str] = []
    clean: list = []

    for msg in messages:
        if isinstance(msg, ToolMessage):
            tool_results.append(msg.content)
        else:
            clean.append(msg)

    if tool_results:
        system_content = _SYSTEM_WITH_RESULTS.format(
            today=today,
            results="\n\n".join(tool_results),
        )
    else:
        system_content = _SYSTEM_BASE.format(today=today)

    return [SystemMessage(content=system_content)] + clean


async def response_node(state: AgentState) -> Dict[str, Any]:
    """Generate response using LLM, injecting any search results into context."""
    messages = state.get("messages", [])
    context = state.get("context", {})

    
    context = state.get("context", {})

    if not messages:
        return {
            "messages": [AIMessage(content="No messages to process")],
            "error": "Empty message history"
        }

    llm_config = context.get("llm", {})
    
    # Get LLM config from app config (not request context)
    config = state.get("config") or load_config()
    llm_config = config.get("llm", {})
    provider = str(llm_config.get("provider", "openai")).lower()
    if provider != "ollama" and not llm_config.get("api_key"):
        return {"error": "Missing LLM_API_KEY in configuration"}


    llm_config = context.get("llm", {})
    llm = get_llm(llm_config)

    try:
        llm_messages = _prepare_messages(messages)
        response = await llm.ainvoke(llm_messages)
        logger.info(f"[LLM RESULT]:\n{response.content if isinstance(response, AIMessage) else response}")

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
