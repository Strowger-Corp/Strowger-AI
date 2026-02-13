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
        self._custom_tools: Dict[str, Dict[str, Any]] = {}

    def register_tool(self, name: str, description: str, handler: callable, input_schema: Dict[str, Any] = None):
        """Register a custom tool dynamically."""
        self._custom_tools[name] = {
            "description": description,
            "handler": handler,
            "input_schema": input_schema or {}
        }
        # Also register in global registry for compatibility
        _TOOL_REGISTRY[name] = handler

    def get_all_tools(self) -> Dict[str, Dict[str, Any]]:
        """Return all registered custom tools."""
        return self._custom_tools

    async def execute_tool(self, name: str, arguments: Dict[str, Any] = None) -> Any:
        """Execute a registered custom tool by name."""
        if name not in self._custom_tools:
            raise ValueError(f"Tool '{name}' not found in registry")
        handler = self._custom_tools[name]["handler"]
        import asyncio
        if asyncio.iscoroutinefunction(handler):
            return await handler(**(arguments or {}))
        return handler(**(arguments or {}))

    def call_tool(self, tool_name, **kwargs):
        """
        Helper method to call a tool by name using the global registry.
        """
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
    return []

@register_tool
def save_feedback(*args, **kwargs) -> bool:
    """Mock implementation for feedback saving."""
    return True

# --- Gmail Draft Tools (via gmail.py service) ---

@register_tool
async def gmail_save_draft(user_id: str, email_id: str, subject: str, body: str, tone: str = "formal", recipients: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Save an email reply suggestion as a Gmail draft.
    Delegates to gmail.py service.
    """
    from app.services.mcp.gmail import gmail_save_draft as _gmail_save_draft
    return await _gmail_save_draft(user_id, email_id, subject, body, tone, recipients)

@register_tool
async def gmail_list_drafts(user_id: str) -> Dict[str, Any]:
    """
    List all unsent email drafts for a user.
    Delegates to gmail.py service.
    """
    from app.services.mcp.gmail import gmail_list_drafts as _gmail_list_drafts
    return await _gmail_list_drafts(user_id)

@register_tool
async def gmail_send_draft(user_id: str, draft_id: str) -> Dict[str, Any]:
    """
    Send a saved draft.
    Delegates to gmail.py service.
    """
    from app.services.mcp.gmail import gmail_send_draft as _gmail_send_draft
    return await _gmail_send_draft(user_id, draft_id)

@register_tool
async def gmail_delete_draft(user_id: str, draft_id: str) -> Dict[str, bool]:
    """
    Delete a draft without sending.
    Delegates to gmail.py service.
    """
    from app.services.mcp.gmail import gmail_delete_draft as _gmail_delete_draft
    return await _gmail_delete_draft(user_id, draft_id)

@register_tool
async def gmail_get_email(user_id: str, email_id: str) -> Dict[str, Any]:
    """
    Get email content by ID.
    Retrieves email with subject, body, sender, and metadata.
    """
    from app.services.mcp.gmail import gmail_get_email as _gmail_get_email
    return await _gmail_get_email(user_id, email_id)

@register_tool
async def gmail_add_label(user_id: str, email_id: str, label_name: str) -> Dict[str, Any]:
    """
    Add a label to an email.
    Creates the label if it doesn't exist.
    """
    from app.services.mcp.gmail import gmail_add_label as _gmail_add_label
    return await _gmail_add_label(user_id, email_id, label_name)

@register_tool
async def gmail_mark_as_read(user_id: str, email_id: str) -> Dict[str, Any]:
    """
    Mark an email as read.
    Removes the UNREAD label from the email.
    """
    from app.services.mcp.gmail import gmail_mark_as_read as _gmail_mark_as_read
    return await _gmail_mark_as_read(user_id, email_id)

@register_tool
async def gmail_archive(user_id: str, email_id: str) -> Dict[str, Any]:
    """
    Archive an email.
    Removes the INBOX label, keeping the email accessible in All Mail.
    """
    from app.services.mcp.gmail import gmail_archive as _gmail_archive
    return await _gmail_archive(user_id, email_id)

