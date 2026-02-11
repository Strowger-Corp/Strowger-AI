import asyncio
from typing import Dict, Any, List
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent
from .tools import ToolRegistry
from app.utils.logger import get_logger

logger = get_logger(__name__)

class MCPServer:
    """
    MCP Server for creating custom MCP tools.
    
    TODO: Implement your custom MCP server:
    - Register custom tools
    - Handle tool execution
    - Define tool schemas
    """
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.server = Server("strowger-mcp-server")
        self.tool_registry = ToolRegistry()
        self._setup_handlers()
    
    def _setup_handlers(self):
        """Setup MCP server handlers."""
        @self.server.list_tools()
        async def list_tools() -> List[Tool]:
            """List all registered tools."""
            tools = []
            for tool_name, tool_info in self.tool_registry.get_all_tools().items():
                tools.append(Tool(
                    name=tool_name,
                    description=tool_info.get("description", ""),
                    inputSchema=tool_info.get("input_schema", {})
                ))
            return tools
        
        @self.server.call_tool()
        async def call_tool(name: str, arguments: Dict[str, Any]) -> List[TextContent]:
            """Execute a tool."""
            try:
                result = await self.tool_registry.execute_tool(name, arguments)
                return [TextContent(type="text", text=str(result))]
            except Exception as e:
                logger.error(f"Tool execution error for {name}: {e}")
                return [TextContent(type="text", text=f"Error: {str(e)}")]
    
    def register_tool(self, name: str, description: str, handler: callable, input_schema: Dict[str, Any] = None):
        """
        Register a custom tool.
        
        TODO: Add tool validation, schema validation
        """
        self.tool_registry.register_tool(name, description, handler, input_schema)
        logger.info(f"Registered custom tool: {name}")
    
    async def run(self):
        """Run the MCP server."""
        async with stdio_server() as (read_stream, write_stream):
            await self.server.run(
                read_stream,
                write_stream,
                self.server.create_initialization_options()
            )
    
    async def execute(self, name: str, arguments: Dict[str, Any]) -> str:
        """
        Execute a tool through the MCP server (in-process).
        This is the entry-point for in-process MCP calls --
        it routes through MCPServer's own tool_registry so that
        list_tools / call_tool handlers stay in sync.
        """
        return await self.tool_registry.execute_tool(name, arguments)

    def start(self):
        """Start the MCP server."""
        asyncio.run(self.run())


# ---------------------------------------------------------------------------
# Singleton -- one MCPServer for the whole process lifetime.
# Orchestrator creates it; nodes retrieve it via get_mcp_server().
# ---------------------------------------------------------------------------
_mcp_server: MCPServer | None = None


def get_mcp_server() -> MCPServer:
    """Return the singleton MCPServer, creating it if needed."""
    global _mcp_server
    if _mcp_server is None:
        _mcp_server = MCPServer()
    return _mcp_server


def set_mcp_server(server: MCPServer) -> None:
    """Set the singleton (called by Orchestrator so config is respected)."""
    global _mcp_server
    _mcp_server = server
