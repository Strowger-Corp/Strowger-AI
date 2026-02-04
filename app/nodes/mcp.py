from typing import Dict, Any
from langchain_core.messages import ToolMessage
from app.utils.state import AgentState
from app.utils.logger import get_logger

logger = get_logger(__name__)

async def mcp_tool_node(state: AgentState) -> Dict[str, Any]:
    """
    Simple example: Call MCP tool and return result
    """
    messages = state.get("messages", [])
    mcp_tools_needed = state.get("mcp_tools_needed", [])
    
    if not mcp_tools_needed:
        return {"needs_mcp_tools": False}
    
    # Get first tool call
    tool_call = mcp_tools_needed[0]
    tool_name = tool_call.get("name")
    
    # TODO: Actually call the MCP tool here
    # For now, just return a mock result
    result = f"Tool {tool_name} executed successfully"
    
    tool_message = ToolMessage(
        content=result,
        tool_call_id=tool_call.get("id", "")
    )
    
    return {
        "messages": messages + [tool_message],
        "needs_mcp_tools": False,
        "mcp_tools_needed": []
    }
