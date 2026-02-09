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
    tool_name = tool_call.get("name") or state.get("tool_name")
    raw_args = tool_call.get("arguments")
    tool_args = raw_args if isinstance(raw_args, dict) else {}
    tool_call_id = tool_call.get("id", tool_name or "")
    server_name = tool_call.get("server_name")

    if not tool_name:
        return {
            "error": "Missing MCP tool name",
            "needs_mcp_tools": False,
            "mcp_tools_needed": []
        }

    try:
        result = await mcp_client.call_tool(
            tool_name=tool_name,
            arguments=tool_args,
            server_name=server_name
        )
        result_text = str(result)
        tool_message = ToolMessage(content=result_text, tool_call_id=tool_call_id)
        return {
            "messages": messages + [tool_message],
            "tool_result": result,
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
