"""MCP servers for Supabase integration — moved from src/ files."""
import json
import os
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
import uuid


class MockSupabaseMCPServer:
    """Local mock Supabase server that mimics real Supabase API."""

    def __init__(self, data_path: str = None, user_id: Optional[str] = None):
        if data_path is None:
            data_path = os.path.join(
                os.path.dirname(__file__), "..", "..", "data", "mock_history.json"
            )
        self.data_path = os.path.abspath(data_path)
        self.user_id = user_id
        self._ensure_file_exists()

    def _ensure_file_exists(self):
        """Create mock data file if it doesn't exist."""
        if not os.path.exists(self.data_path):
            os.makedirs(os.path.dirname(self.data_path), exist_ok=True)
            with open(self.data_path, "w") as f:
                json.dump([], f)

    def get_user_history(self) -> List[Dict[str, Any]]:
        """Fetch mocked user history."""
        with open(self.data_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if self.user_id:
            data = [d for d in data if d.get("user_id") == self.user_id]
        return data

    def save_feedback(self, item_id: str, feedback: Dict[str, Any]) -> bool:
        """Update feedback on a history item in mock file."""
        try:
            data = self.get_user_history()
            for item in data:
                if str(item.get("id")) == str(item_id):
                    item.setdefault("feedback", {}).update(feedback)
            with open(self.data_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            return True
        except Exception as e:
            print(f"Error saving feedback to mock: {e}")
            return False

    def add_history_item(self, text: str, tags: List[str]) -> Optional[Dict[str, Any]]:
        """Insert a new history item into mock file."""
        try:
            data = self.get_user_history()
            item = {
                "id": str(uuid.uuid4()),
                "text": text,
                "tags": tags,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "user_id": self.user_id,
            }
            data.append(item)
            with open(self.data_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            return item
        except Exception as e:
            print(f"Error adding history item to mock: {e}")
            return None


class SupabaseMCPServer:
    """Real Supabase MCP server (requires SUPABASE_URL and SUPABASE_ANON_KEY env vars)."""

    def __init__(self, url: str, key: str, user_id: Optional[str] = None):
        try:
            from supabase import create_client
        except ImportError:
            raise ImportError("supabase required. Install with: pip install supabase")
        
        self.client = create_client(url, key)
        self.user_id = user_id

    def get_user_history(self) -> List[Dict[str, Any]]:
        """Fetch user history from Supabase."""
        query = self.client.table("user_history").select("*")
        if self.user_id:
            query = query.eq("user_id", self.user_id)
        response = query.execute()
        return response.data if hasattr(response, "data") else []

    def save_feedback(self, item_id: str, feedback: Dict[str, Any]) -> bool:
        """Update feedback on Supabase."""
        try:
            self.client.table("user_history").update({"feedback": feedback}).eq("id", item_id).execute()
            return True
        except Exception as e:
            print(f"Error saving feedback to Supabase: {e}")
            return False

    def add_history_item(self, text: str, tags: List[str]) -> Optional[Dict[str, Any]]:
        """Insert a new history item into Supabase."""
        try:
            item = {
                "text": text,
                "tags": tags,
                "user_id": self.user_id,
            }
            response = self.client.table("user_history").insert(item).execute()
            return response.data[0] if response.data else None
        except Exception as e:
            print(f"Error adding history item to Supabase: {e}")
            return None

__all__ = ["MockSupabaseMCPServer", "SupabaseMCPServer"]
