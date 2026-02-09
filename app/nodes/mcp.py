from typing import Dict, Any
from langchain_core.messages import ToolMessage
from app.utils.state import AgentState
from app.utils.logger import get_logger
from app.services.mcp.server import get_mcp_server

logger = get_logger(__name__)

async def mcp_tool_node(state: AgentState) -> Dict[str, Any]:
    """
    Simple example: Call MCP tool and return result
    """
    messages = state.get("messages", [])
    mcp_tools_needed = state.get("mcp_tools_needed") or []
    mcp_client = state.get("mcp_client")

    if not mcp_tools_needed:
        return {"needs_mcp_tools": False}

    if mcp_client is None:
        return {
            "error": "MCP client is not available in state",
            "needs_mcp_tools": False,
            "mcp_tools_needed": []
        }

    # Get first tool call
    tool_call = mcp_tools_needed[0]
    tool_name = tool_call.get("name")
    
    result = await get_mcp_server().execute(tool_name, tool_call.get("arguments", {}))
    logger.info(f"[TOOL RESULT] {tool_name}:\n{result}")

    tool_message = ToolMessage(
        content=result,
        tool_call_id=tool_call.get("id", "")
    )
    
    return {
        "messages": messages + [tool_message],
        "needs_mcp_tools": False,
        "mcp_tools_needed": []
    }


def fetch_history(mode: str = "mock", user_id: str = None, mock_data_path: str = None):
    mcp = get_mcp_server(mode=mode, user_id=user_id, mock_data_path=mock_data_path)
    return mcp.get_user_history()

__all__ = ["fetch_history"]
