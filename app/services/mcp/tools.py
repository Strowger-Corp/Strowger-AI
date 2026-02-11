import os
from typing import Dict, Callable, Any, List, Optional

# --- 1. Setup & Configuration ---
MODE = os.getenv("STROWGER_MODE", "mock")

# Mock DB storage for local dev
MOCK_NOTES_DB = [] 
MOCK_PREFS_DB = []

# Lazy load Supabase to prevent import errors in Mock mode
_supabase_client = None

def _get_supabase():
    global _supabase_client
    if MODE == "real" and _supabase_client is None:
        from supabase import create_client
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_ANON_KEY")
        if url and key:
            _supabase_client = create_client(url, key)
    return _supabase_client

# --- 2. Functional Registry (Required by __init__.py imports) ---
# This satisfies: `from .tools import register_tool, get_tool`
_TOOL_REGISTRY: Dict[str, Callable] = {}

def register_tool(func: Callable) -> Callable:
    """Decorator to register a tool into the global registry."""
    _TOOL_REGISTRY[func.__name__] = func
    return func

def get_tool(name: str) -> Optional[Callable]:
    """Retrieve a tool function by name."""
    return _TOOL_REGISTRY.get(name)

# --- 3. Class Registry (Required by server.py imports) ---
# This satisfies: `from .tools import ToolRegistry`
class ToolRegistry:
    """
    Object-based registry used by the MCP Server.

    Stores tools with their metadata (description, handler, input_schema)
    so the MCP server can list and execute them.
    """
    def __init__(self, mode=None):
        self.mode = mode or MODE
        self._tools: Dict[str, Dict[str, Any]] = {}

    def register_tool(self, name: str, description: str, handler: Callable, input_schema: Dict[str, Any] = None):
        """Register a custom tool dynamically."""
        self._tools[name] = {
            "description": description,
            "handler": handler,
            "input_schema": input_schema or {},
        }
        # Also register in global registry for compatibility
        _TOOL_REGISTRY[name] = handler

    def get_all_tools(self) -> Dict[str, Dict[str, Any]]:
        """Return all registered tools."""
        return self._tools

    def get_tool(self, name: str) -> Optional[Dict[str, Any]]:
        """Get a single tool by name."""
        return self._tools.get(name)

    async def execute_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        """Execute a registered tool by name."""
        tool = self._tools.get(name)
        if not tool:
            raise ValueError(f"Tool '{name}' not found")
        handler = tool["handler"]
        import asyncio
        if asyncio.iscoroutinefunction(handler):
            return await handler(**arguments)
        return handler(**arguments)

    def call_tool(self, tool_name, **kwargs):
        """Legacy helper to call a tool from the global functional registry."""
        func = _TOOL_REGISTRY.get(tool_name)
        if func:
            return func(**kwargs)
        raise ValueError(f"Tool {tool_name} not found")

# --- 4. Tool Implementations ---

# --- Note Tools ---

@register_tool
def create_note(user_id: str, content: str, metadata: Optional[dict] = None, embedding: Optional[List[float]] = None) -> List[dict]:
    data = {"user_id": user_id, "content": content, "metadata": metadata or {}}
    
    if MODE == "real":
        client = _get_supabase()
        if client:
            # Only include embedding if provided (to avoid errors during updates without it)
            if embedding:
                data["embedding"] = embedding
            response = client.table("user_notes").insert(data).execute()
            return response.data
            
    # Mock save
    note = {
        "id": f"mock_{len(MOCK_NOTES_DB)}", 
        "user_id": user_id, 
        "content": content, 
        "metadata": metadata,
        "embedding": embedding # Store in mock DB too
    }
    MOCK_NOTES_DB.append(note)
    return [note]

@register_tool
def fetch_notes(user_id: str) -> List[dict]:
    if MODE == "real":
        client = _get_supabase()
        if client:
            # Select embedding column too
            response = client.table("user_notes").select("*").eq("user_id", user_id).execute()
            return response.data
    return [n for n in MOCK_NOTES_DB if n["user_id"] == user_id]

@register_tool
def create_preference(user_id: str, category: str, key: str, value: Any, source_note_id: Optional[str] = None) -> List[dict]:
    if MODE == "real":
        client = _get_supabase()
        if client:
            response = client.table("user_preferences").upsert({
                "user_id": user_id, "category": category, "key": key, "value": value, "source_note_id": source_note_id
            }).execute()
            return response.data
    # Fallback to Mock
    pref = {"id": f"mock_pref_{len(MOCK_PREFS_DB)}", "user_id": user_id, "category": category, "key": key, "value": value}
    MOCK_PREFS_DB.append(pref)
    return [pref]

@register_tool
def fetch_preferences(user_id: str) -> List[dict]:
    if MODE == "real":
        client = _get_supabase()
        if client:
            response = client.table("user_preferences").select("*").eq("user_id", user_id).execute()
            return response.data
    return [p for p in MOCK_PREFS_DB if p["user_id"] == user_id]

# --- Legacy/History Tools (Placeholders to keep existing app working) ---
# These ensure that if the server tries to call them, they don't crash the system.

@register_tool
def get_user_history(*args, **kwargs) -> List[dict]:
    """Mock implementation for history retrieval if real one is missing."""
    # In a real integration, this would call the history MCP server
    return []

@register_tool
def save_feedback(*args, **kwargs) -> bool:
    """Mock implementation for feedback saving."""
    return True
