from typing import Dict, Any
from langchain_core.messages import ToolMessage
from app.utils.state import AgentState
from app.utils.logger import get_logger
from app.services.mcp.server import get_mcp_server
from app.utils.observability import MCPToolsTracker

logger = get_logger(__name__)


async def mcp_tool_node(state: AgentState) -> Dict[str, Any]:
    """Execute MCP tools (in-process or external), with chaining support."""
    messages = state.get("messages", [])
    mcp_tools_needed = state.get("mcp_tools_needed") or []
    mcp_client = state.get("mcp_client")

    if not mcp_tools_needed:
        return {"needs_mcp_tools": False}

    session_id = state.get("session_id")
    server = get_mcp_server()
    results = {}
    tool_messages = []

    with MCPToolsTracker(session_id=session_id) as tracker:
        for tool_call in mcp_tools_needed:
            tool_name = tool_call.get("name")
            arguments = tool_call.get("arguments", {})
            tool_call_id = tool_call.get("id", tool_name or "")
            depends_on = tool_call.get("depends_on")
            server_name = tool_call.get("server_name")

            if not tool_name:
                tool_messages.append(ToolMessage(
                    content="Error: missing tool name",
                    tool_call_id=tool_call_id
                ))
                continue

            # Chain: inject previous tool result as context
            if depends_on and depends_on in results:
                prev_result = results[depends_on]
                if "description" in arguments:
                    arguments["description"] = f"{arguments['description']}\n\nContexte:\n{prev_result}"
                else:
                    arguments["description"] = f"Contexte:\n{prev_result}"

            with tracker.track_tool(tool_name, arguments) as tool_tracker:
                try:
                    # In-process first, then external MCP client
                    registered = server.tool_registry.get_all_tools()
                    if tool_name in registered:
                        result = await server.execute(tool_name, arguments)
                    elif mcp_client:
                        result_obj = await mcp_client.call_tool(
                            tool_name=tool_name,
                            arguments=arguments,
                            server_name=server_name
                        )
                        result = str(result_obj)
                    else:
                        result = f"Tool '{tool_name}' not found in MCPServer or MCPClient"

                    logger.info(f"[TOOL RESULT] {tool_name}:\n{result[:500]}...")
                    results[tool_name] = result
                    tool_messages.append(ToolMessage(content=result, tool_call_id=tool_call_id))
                    tool_tracker.set_result(result, success=True)

                except Exception as e:
                    logger.error(f"MCP tool execution failed for {tool_name}: {e}")
                    error_msg = f"Tool '{tool_name}' failed: {str(e)}"
                    tool_messages.append(ToolMessage(content=error_msg, tool_call_id=tool_call_id))
                    tool_tracker.set_result(error_msg, success=False)

    return {
        "messages": messages + tool_messages,
        "tool_result": results.get(mcp_tools_needed[-1].get("name")) if results else None,
        "needs_mcp_tools": False,
        "mcp_tools_needed": []
    }
