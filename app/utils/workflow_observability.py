"""
Workflow Logging & Observability Module (#19)

Complete structured logging for the entire LangGraph workflow:
- Workflow execution (start → end)
- Decision node (routing, query enhancement)
- MCP Tools node (tool execution)
- Response node (LLM generation)

All logs in JSON format for easy parsing and analytics.
"""

import json
import time
from typing import Dict, Any, Optional, List
from contextlib import contextmanager
from app.utils.logger import get_logger

logger = get_logger(__name__)


# ===========================================================================
# Workflow-Level Tracking
# ===========================================================================

class WorkflowTracker:
    """
    Track entire workflow execution from start to finish.

    Usage:
        with WorkflowTracker(user_input) as tracker:
            # ... workflow execution ...
            tracker.add_node("decision", duration_ms=123.4)
            tracker.add_node("mcp_tools", duration_ms=456.7, tools_executed=["web_search"])
            tracker.add_node("response", duration_ms=789.0)
    """

    def __init__(self, user_input: str, session_id: Optional[str] = None):
        self.user_input = user_input
        self.session_id = session_id
        self.start_time = None
        self.nodes_executed = []
        self.error = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration_ms = (time.time() - self.start_time) * 1000

        if exc_type is not None:
            self.error = str(exc_val)

        _log_workflow_execution(
            self.user_input,
            self.nodes_executed,
            duration_ms,
            self.error,
            self.session_id
        )

        return False

    def add_node(self, node_name: str, duration_ms: float, **metadata):
        """Add a node execution to the workflow trace."""
        self.nodes_executed.append({
            "node": node_name,
            "duration_ms": round(duration_ms, 2),
            **metadata
        })


def _log_workflow_execution(
    user_input: str,
    nodes_executed: List[Dict[str, Any]],
    total_duration_ms: float,
    error: Optional[str] = None,
    session_id: Optional[str] = None,
):
    """Log complete workflow execution trace."""
    log_data = {
        "type": "WORKFLOW",
        "user_input": user_input[:200],
        "session_id": session_id,
        "total_duration_ms": round(total_duration_ms, 2),
        "nodes_count": len(nodes_executed),
        "nodes": nodes_executed,
        "success": error is None,
    }

    if error:
        log_data["error"] = error

    logger.info(f"[WORKFLOW OBSERVABILITY] {json.dumps(log_data, ensure_ascii=False)}")


# ===========================================================================
# Decision Node Tracking
# ===========================================================================

class DecisionTracker:
    """
    Track routing decisions in the decision node.

    Usage:
        with DecisionTracker(user_input) as tracker:
            # ... routing logic ...
            tracker.set_method("llm")
            tracker.set_tool({"tool": "web_search", "query": "..."})
            tracker.track_query_enhancement("bitcoin", "prix bitcoin 2026")
    """

    def __init__(self, user_input: str):
        self.user_input = user_input
        self.start_time = None
        self.method = None
        self.decision = {}
        self.original_query = None
        self.enhanced_query = None
        self.error = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration_ms = (time.time() - self.start_time) * 1000

        if exc_type is not None:
            self.error = str(exc_val)
            self.method = "error"

        log_decision(
            self.user_input,
            self.decision,
            self.method or "unknown",
            duration_ms,
            self.original_query,
            self.enhanced_query,
            self.error
        )

        return False

    def set_method(self, method: str):
        """Set routing method: 'llm', 'keyword_fallback', 'error', 'default'."""
        self.method = method

    def set_tool(self, decision: Dict[str, Any]):
        """Set the routing decision (tool + params)."""
        self.decision = decision

    def track_query_enhancement(self, original: str, enhanced: str):
        """Track query enhancement (before/after)."""
        self.original_query = original
        self.enhanced_query = enhanced

    def set_error(self, error: str):
        """Mark decision as failed with error message."""
        self.error = error
        self.method = "error"


def log_decision(
    user_input: str,
    decision: Dict[str, Any],
    method: str,
    duration_ms: float,
    original_query: Optional[str] = None,
    enhanced_query: Optional[str] = None,
    error: Optional[str] = None,
):
    """Log structured decision metadata for observability."""
    log_data = {
        "type": "DECISION",
        "user_input": user_input[:200],
        "method": method,
        "duration_ms": round(duration_ms, 2),
        "tool": _extract_tool_name(decision),
        "success": error is None,
    }

    # Add query enhancement tracking
    if original_query and enhanced_query and original_query != enhanced_query:
        log_data["query_enhancement"] = {
            "original": original_query,
            "enhanced": enhanced_query,
            "added_keywords": list(set(enhanced_query.split()) - set(original_query.split()))
        }

    # Add error info
    if error:
        log_data["error"] = str(error)

    # Add decision details (tool + key params only)
    if decision.get("tool"):
        log_data["params"] = {
            k: v for k, v in decision.items()
            if k not in ("tool",) and v is not None
        }
    elif decision.get("tools"):
        log_data["chained_tools"] = [
            {"tool": t.get("tool"), "depends_on": t.get("depends_on")}
            for t in decision["tools"]
        ]

    logger.info(f"[DECISION OBSERVABILITY] {json.dumps(log_data, ensure_ascii=False)}")


# ===========================================================================
# MCP Tools Node Tracking
# ===========================================================================

class MCPToolsTracker:
    """
    Track MCP tool executions.

    Usage:
        with MCPToolsTracker() as tracker:
            for tool in tools_to_execute:
                with tracker.track_tool(tool["name"]) as tool_tracker:
                    result = await execute_tool(tool)
                    tool_tracker.set_result(result, success=True)
    """

    def __init__(self):
        self.start_time = None
        self.tools_executed = []
        self.error = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration_ms = (time.time() - self.start_time) * 1000

        if exc_type is not None:
            self.error = str(exc_val)

        log_mcp_tools(self.tools_executed, duration_ms, self.error)

        return False

    @contextmanager
    def track_tool(self, tool_name: str, arguments: Optional[Dict] = None):
        """Context manager for tracking individual tool execution."""
        tool_tracker = _ToolExecutionTracker(tool_name, arguments or {})
        with tool_tracker:
            yield tool_tracker
        self.tools_executed.append(tool_tracker.get_summary())


class _ToolExecutionTracker:
    """Internal: tracks single tool execution."""

    def __init__(self, tool_name: str, arguments: Dict[str, Any]):
        self.tool_name = tool_name
        self.arguments = arguments
        self.start_time = None
        self.result = None
        self.success = False
        self.error = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self.error = str(exc_val)
            self.success = False
        return False

    def set_result(self, result: Any, success: bool = True):
        """Set tool execution result."""
        self.result = str(result)[:500] if result else None  # Truncate
        self.success = success

    def get_summary(self) -> Dict[str, Any]:
        """Get execution summary."""
        duration_ms = (time.time() - self.start_time) * 1000 if self.start_time else 0
        return {
            "tool": self.tool_name,
            "duration_ms": round(duration_ms, 2),
            "success": self.success,
            "result_length": len(self.result) if self.result else 0,
            "error": self.error,
        }


def log_mcp_tools(
    tools_executed: List[Dict[str, Any]],
    total_duration_ms: float,
    error: Optional[str] = None,
):
    """Log MCP tools execution summary."""
    log_data = {
        "type": "MCP_TOOLS",
        "total_duration_ms": round(total_duration_ms, 2),
        "tools_count": len(tools_executed),
        "tools": tools_executed,
        "success": error is None and all(t.get("success", False) for t in tools_executed),
    }

    if error:
        log_data["error"] = error

    logger.info(f"[MCP_TOOLS OBSERVABILITY] {json.dumps(log_data, ensure_ascii=False)}")


# ===========================================================================
# Response Node Tracking
# ===========================================================================

class ResponseTracker:
    """
    Track LLM response generation.

    Usage:
        with ResponseTracker(model="gemini-2.5-flash", has_tool_results=True) as tracker:
            response = await llm.ainvoke(messages)
            tracker.set_response(response.content)
    """

    def __init__(self, model: str, has_tool_results: bool = False):
        self.model = model
        self.has_tool_results = has_tool_results
        self.start_time = None
        self.response_length = 0
        self.error = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration_ms = (time.time() - self.start_time) * 1000

        if exc_type is not None:
            self.error = str(exc_val)

        log_response(
            self.model,
            duration_ms,
            self.response_length,
            self.has_tool_results,
            self.error
        )

        return False

    def set_response(self, response_content: str):
        """Set the generated response."""
        self.response_length = len(response_content) if response_content else 0


def log_response(
    model: str,
    duration_ms: float,
    response_length: int,
    used_tool_results: bool,
    error: Optional[str] = None,
):
    """Log LLM response generation."""
    log_data = {
        "type": "RESPONSE",
        "model": model,
        "duration_ms": round(duration_ms, 2),
        "response_length": response_length,
        "used_tool_results": used_tool_results,
        "success": error is None,
    }

    if error:
        log_data["error"] = error

    logger.info(f"[RESPONSE OBSERVABILITY] {json.dumps(log_data, ensure_ascii=False)}")


# ===========================================================================
# Helpers
# ===========================================================================

def _extract_tool_name(decision: Dict[str, Any]) -> Optional[str]:
    """Extract tool name from decision dict."""
    if decision.get("tool"):
        return decision["tool"]
    elif decision.get("tools") and len(decision["tools"]) > 0:
        return decision["tools"][0].get("tool")
    return None


# ===========================================================================
# Backward Compatibility (for decision.py)
# ===========================================================================

# Alias for backward compatibility
log_decision_simple = log_decision
track_decision = DecisionTracker


@contextmanager
def track_mcp_execution():
    """Shorthand for MCPToolsTracker."""
    tracker = MCPToolsTracker()
    with tracker:
        yield tracker


@contextmanager
def track_response_generation(model: str, has_tool_results: bool = False):
    """Shorthand for ResponseTracker."""
    tracker = ResponseTracker(model, has_tool_results)
    with tracker:
        yield tracker
