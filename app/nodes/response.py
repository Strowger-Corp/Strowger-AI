import datetime
from typing import Dict, Any
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from app.utils.state import AgentState
from app.utils.logger import get_logger
from app.utils.llm_factory import get_llm_with_fallback
from app.utils.workflow_observability import ResponseTracker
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

IMPORTANT: The tool results below represent actions that have ALREADY been executed on behalf of the user.
- If an event was created/deleted → CONFIRM it was done (do NOT give manual steps).
- If events are listed → present them clearly to the user.
- If search results are provided → use them to answer the user's question.
Do not say you cannot access the internet — the results are already provided.

--- tool results start ---
{results}
--- tool results end ---"""


def _prepare_messages_with_tool_results(messages: list) -> list:
    """Separate ToolMessages and inject their content into a SystemMessage.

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

    if not messages:
        return {
            "messages": [AIMessage(content="No messages to process")],
            "error": "Empty message history"
        }

    # Get LLM config from app config (teammate pattern)
    config = state.get("config") or load_config()
    llm_config = config.get("llm", {})

    # Skip api_key check for ollama (local, no key needed)
    provider = str(llm_config.get("provider", "openai")).lower()
    # Ollama and Bedrock don't require API keys (Bedrock uses boto3 credentials from env)
    if provider not in ("ollama", "bedrock") and not llm_config.get("api_key"):
        return {"error": "Missing LLM_API_KEY in configuration"}

    llm = get_llm_with_fallback(llm_config)

    # Check if we have tool results to track
    has_tool_results = any(isinstance(msg, ToolMessage) for msg in messages)
    model_name = llm_config.get("model", "unknown")

    # Track response generation with observability
    with ResponseTracker(model_name, has_tool_results) as tracker:
        try:
            llm_messages = _prepare_messages_with_tool_results(messages)
            response = await llm.ainvoke(llm_messages)
            logger.info(f"[LLM RESULT]:\n{response.content if isinstance(response, AIMessage) else response}")

            if isinstance(response, AIMessage):
                tracker.set_response(response.content)
                return {
                    "messages": messages + [response],
                    "response": response.content
                }
            else:
                tracker.set_response(str(response))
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
