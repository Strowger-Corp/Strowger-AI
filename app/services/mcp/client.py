import asyncio
from typing import Dict, Any, List, Optional
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from app.utils.logger import get_logger

logger = get_logger(__name__)

class MCPClient:
    """
    MCP Client for connecting to public MCP servers.
    
    TODO: Implement connection management:
    - Connect to external MCP servers
    - Handle reconnections
    - Manage connection pool
    """
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.sessions: Dict[str, ClientSession] = {}
        self.connections: Dict[str, Any] = {}
        self.tools_cache: Dict[str, List[Dict[str, Any]]] = {}
    
    async def connect(self, server_name: str, server_config: Dict[str, Any]):
        """
        Connect to an MCP server.
        
        TODO: Add connection retry logic, validation
        """
        if server_name in self.sessions:
            logger.warning(f"Already connected to {server_name}")
            return
        
        try:
            server_params = StdioServerParameters(
                command=server_config.get("command"),
                args=server_config.get("args", []),
                env=server_config.get("env", {})
            )
            
            stdio_transport = await stdio_client(server_params)
            read, write = stdio_transport
            
            session = ClientSession(read, write)
            await session.initialize()
            
            self.sessions[server_name] = session
            self.connections[server_name] = stdio_transport
            
            tools = await session.list_tools()
            self.tools_cache[server_name] = tools.tools if hasattr(tools, 'tools') else []
            
            logger.info(f"Connected to MCP server: {server_name}")
        except Exception as e:
            logger.error(f"Failed to connect to MCP server {server_name}: {e}")
            raise
    
    async def list_tools(self, server_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        List available tools from MCP server(s).
        
        TODO: Add caching, filtering, formatting
        """
        if server_name:
            return self.tools_cache.get(server_name, [])
        
        all_tools = []
        for tools in self.tools_cache.values():
            all_tools.extend(tools)
        return all_tools
    
    async def call_tool(self, tool_name: str, arguments: Dict[str, Any], server_name: Optional[str] = None) -> Any:
        """
        Call a tool from an MCP server.
        
        TODO: Add validation, timeout handling, retry logic
        """
        if server_name:
            if server_name not in self.sessions:
                raise ValueError(f"Server {server_name} not connected")
            
            session = self.sessions[server_name]
            result = await session.call_tool(tool_name, arguments)
            return result
        
        # Search all servers
        for name, session in self.sessions.items():
            tools = self.tools_cache.get(name, [])
            if any(tool.name == tool_name for tool in tools):
                result = await session.call_tool(tool_name, arguments)
                return result
        
        raise ValueError(f"Tool {tool_name} not found in any connected server")
    
    async def disconnect(self, server_name: str):
        """Disconnect from an MCP server."""
        if server_name in self.sessions:
            session = self.sessions[server_name]
            if hasattr(session, 'close'):
                await session.close()
            del self.sessions[server_name]
        
        if server_name in self.connections:
            conn = self.connections[server_name]
            if hasattr(conn, 'close'):
                await conn.close()
            del self.connections[server_name]
        
        if server_name in self.tools_cache:
            del self.tools_cache[server_name]
        
        logger.info(f"Disconnected from MCP server: {server_name}")
    
    async def disconnect_all(self):
        """Disconnect from all MCP servers."""
        for server_name in list(self.sessions.keys()):
            await self.disconnect(server_name)
