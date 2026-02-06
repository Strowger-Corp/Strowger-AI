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

    if not mcp_tools_needed:
        return {"needs_mcp_tools": False}

    # Get first tool call
    tool_call = mcp_tools_needed[0]
    tool_name = tool_call.get("name")

    try:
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
    except Exception as e:
        logger.error(f"MCP tool execution failed for {tool_name}: {e}")
        return {
            "error": f"MCP tool execution failed: {str(e)}",
            "needs_mcp_tools": False,
            "mcp_tools_needed": []
        }
