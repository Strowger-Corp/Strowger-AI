#!/usr/bin/env python3
"""Node behavior tests for MCP error propagation."""

import unittest
from unittest.mock import patch

import graph.nodes as nodes


class _ClientFailList:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False

    def list_events(self, **_kwargs):
        return {"success": False, "error": "calendar unavailable"}


class _ClientFailCreate:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False

    def create_event(self, **_kwargs):
        return {"success": False, "error": "invalid create payload"}


class TestNodeErrorHandling(unittest.TestCase):
    def test_mcp_list_events_sets_state_error(self):
        with patch("graph.nodes.MCPClient", return_value=_ClientFailList()):
            state = {
                "extracted_params": {
                    "calendarId": "primary",
                    "timeMin": "2026-02-05T12:00:00+01:00",
                    "timeMax": "2026-02-05T17:59:59+01:00",
                    "maxResults": 10,
                }
            }
            result = nodes.mcp_list_events(state)
            self.assertEqual(result["error"], "calendar unavailable")
            self.assertFalse(result["mcp_result"]["ok"])
            self.assertEqual(result["mcp_result"]["tool"], "list_events")

    def test_mcp_create_event_sets_state_error(self):
        with patch("graph.nodes.MCPClient", return_value=_ClientFailCreate()):
            state = {
                "extracted_params": {
                    "calendarId": "primary",
                    "summary": "Test",
                    "start": {"dateTime": "2026-02-05T14:00:00+01:00"},
                    "end": {"dateTime": "2026-02-05T15:00:00+01:00"},
                }
            }
            result = nodes.mcp_create_event(state)
            self.assertEqual(result["error"], "invalid create payload")
            self.assertFalse(result["mcp_result"]["ok"])
            self.assertEqual(result["mcp_result"]["tool"], "create_event")


if __name__ == "__main__":
    unittest.main()
