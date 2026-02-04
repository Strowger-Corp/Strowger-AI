"""MCP Client for interacting with the MCP server via HTTP."""

import os
import requests
from typing import Any, Dict, List, Optional
from dataclasses import dataclass


@dataclass
class MCPToolCall:
    """Represents a call to an MCP tool."""

    name: str
    parameters: Dict[str, Any]


class MCPClient:
    """Client for interacting with the MCP server."""

    def __init__(self, base_url: Optional[str] = None):
        """Initialize the MCP client.

        Args:
            base_url: Base URL of the MCP server. Defaults to http://localhost:3000
        """
        self.base_url = base_url or os.getenv("MCP_SERVER_URL", "http://localhost:3000")

    def __enter__(self):
        """Support for context manager protocol."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Support for context manager protocol."""
        # Pas de nettoyage nécessaire pour HTTP requests
        return False

    def health_check(self) -> Dict[str, Any]:
        """Check if the MCP server is healthy.

        Returns:
            Health check response
        """
        try:
            response = requests.get(f"{self.base_url}/health", timeout=5)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            return {"error": str(e), "status": "unhealthy"}

    def list_tools(self) -> List[Dict[str, Any]]:
        """List all available MCP tools.

        Returns:
            List of available tools with their metadata
        """
        try:
            response = requests.get(f"{self.base_url}/mcp/info", timeout=5)
            response.raise_for_status()
            data = response.json()

            endpoints = data.get("endpoints", [])
            return [
                {
                    "name": f"{ep['method']}:{ep['path']}",
                    "description": ep.get("description", ""),
                    "method": ep["method"],
                    "path": ep["path"]
                }
                for ep in endpoints
            ]
        except Exception as e:
            print(f"[MCP Client] Error listing tools: {e}")
            return []
    
    def list_events(
        self,
        calendar_id: str = "primary",
        time_min: Optional[str] = None,
        time_max: Optional[str] = None,
        max_results: int = 10
    ) -> Dict[str, Any]:
        """Lister les événements"""
        try:
            params = {
                "calendarId": calendar_id,
                "maxResults": max_results
            }
            
            if time_min:
                params["timeMin"] = time_min
            if time_max:
                params["timeMax"] = time_max
            
            response = requests.get(
                f"{self.base_url}/mcp/events",
                params=params,
                timeout=10
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            return {
                "success": False,
                "error": f"Failed to list events: {str(e)}"
            }
    
    def create_event(
        self,
        calendarId: str = "primary",
        summary: str = "",
        start: Dict[str, str] = None,
        end: Dict[str, str] = None,
        description: Optional[str] = None
    ) -> Dict[str, Any]:
        """Créer un événement"""
        try:
            event_data = {
                "calendarId": calendarId,
                "summary": summary,
                "start": start,
                "end": end
            }

            if description:
                event_data["description"] = description

            print(f"[MCP Client] Sending event data: {event_data}")

            response = requests.post(
                f"{self.base_url}/mcp/events/create",
                json={"eventData": event_data},
                timeout=10
            )

            print(f"[MCP Client] Response status: {response.status_code}")
            print(f"[MCP Client] Response body: {response.text}")

            response.raise_for_status()
            result = response.json()

            print(f"[MCP Client] Parsed response: {result}")
            return result
        except requests.exceptions.HTTPError as e:
            error_msg = f"HTTP Error {e.response.status_code}: {e.response.text}"
            print(f"[MCP Client ERROR] {error_msg}")
            return {
                "success": False,
                "error": error_msg
            }
        except Exception as e:
            error_msg = f"Failed to create event: {str(e)}"
            print(f"[MCP Client ERROR] {error_msg}")
            return {
                "success": False,
                "error": error_msg
            }
    
    def delete_event(
        self,
        calendar_id: str,
        event_id: str
    ) -> Dict[str, Any]:
        """Supprimer un événement"""
        try:
            response = requests.delete(
                f"{self.base_url}/mcp/events/delete",
                json={
                    "deleteData": {
                        "calendarId": calendar_id,
                        "eventId": event_id
                    }
                },
                timeout=10
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            return {
                "success": False,
                "error": f"Failed to delete event: {str(e)}"
            }
    
    def update_event(
        self,
        calendarId: str,
        eventId: str,
        summary: Optional[str] = None,
        start: Optional[Dict[str, str]] = None,
        end: Optional[Dict[str, str]] = None,
        description: Optional[str] = None
    ) -> Dict[str, Any]:
        """Mettre à jour un événement"""
        try:
            event_data = {
                "calendarId": calendarId,
                "eventId": eventId
            }

            if summary:
                event_data["summary"] = summary
            if start:
                event_data["start"] = start
            if end:
                event_data["end"] = end
            if description:
                event_data["description"] = description

            print(f"[MCP Client] Sending update data: {event_data}")

            response = requests.put(
                f"{self.base_url}/mcp/events/update",
                json={"eventData": event_data},
                timeout=10
            )

            print(f"[MCP Client] Update response status: {response.status_code}")
            print(f"[MCP Client] Update response body: {response.text}")

            response.raise_for_status()
            result = response.json()

            print(f"[MCP Client] Update parsed response: {result}")
            return result
        except requests.exceptions.HTTPError as e:
            error_msg = f"HTTP Error {e.response.status_code}: {e.response.text}"
            print(f"[MCP Client ERROR] {error_msg}")
            return {
                "success": False,
                "error": error_msg
            }
        except Exception as e:
            error_msg = f"Failed to update event: {str(e)}"
            print(f"[MCP Client ERROR] {error_msg}")
            return {
                "success": False,
                "error": error_msg
            }

    def call_tool(self, tool_call: MCPToolCall) -> Dict[str, Any]:
        """Call an MCP tool.

        Args:
            tool_call: The tool call to execute

        Returns:
            Result of the tool call
        """
        # Parse tool name (format: "METHOD:/path")
        parts = tool_call.name.split(":", 1)
        if len(parts) != 2:
            return {
                "success": False,
                "error": f"Invalid tool name format: {tool_call.name}. Expected 'METHOD:/path'"
            }

        method, path = parts

        # Health endpoint doesn't have /mcp prefix
        if path == "/health":
            url = f"{self.base_url}{path}"
        else:
            url = f"{self.base_url}/mcp{path}"

        try:
            # Prepare request options
            options = {
                "timeout": 10,
                "headers": {"Content-Type": "application/json"}
            }

            # Handle different HTTP methods
            if method == "GET":
                # For GET requests, use query parameters
                options["params"] = tool_call.parameters
                response = requests.get(url, **options)

            elif method == "POST":
                # For POST requests, send parameters in body
                if "/events/create" in path:
                    # Wrap in eventData for create operations
                    body = {"eventData": tool_call.parameters}
                else:
                    body = tool_call.parameters
                response = requests.post(url, json=body, **options)

            elif method == "PUT":
                # For PUT requests, send parameters in body
                if "/events/update" in path:
                    # Wrap in eventData for update operations
                    body = {"eventData": tool_call.parameters}
                else:
                    body = tool_call.parameters
                response = requests.put(url, json=body, **options)

            elif method == "DELETE":
                # For DELETE requests, send parameters in body
                if "/events" in path:
                    # Wrap in deleteData for delete operations
                    body = {
                        "deleteData": {
                            "calendarId": tool_call.parameters.get("calendarId"),
                            "eventId": tool_call.parameters.get("eventId")
                        }
                    }
                else:
                    body = tool_call.parameters
                response = requests.delete(url, json=body, **options)

            else:
                return {
                    "success": False,
                    "error": f"Unsupported HTTP method: {method}"
                }

            # Parse response
            response.raise_for_status()
            data = response.json()

            # Check if the MCP server returned an error
            if isinstance(data, dict) and data.get("success") is False:
                return {
                    "success": False,
                    "error": data.get("error", {}).get("message", "Unknown error")
                }

            return {
                "success": True,
                "data": data.get("data", data)
            }

        except requests.exceptions.RequestException as e:
            return {
                "success": False,
                "error": f"HTTP request failed: {str(e)}"
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"Unexpected error: {str(e)}"
            }
