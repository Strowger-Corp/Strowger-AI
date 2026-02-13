"""Unified observability — structured JSON logging + Langfuse tracing."""

import json
import time
from functools import wraps
from typing import Any, Dict, List, Optional
from contextlib import contextmanager

from app.utils.logger import get_logger
from app.utils import langfuse_integration as lf

logger = get_logger(__name__)


def log_event(event_type: str, data: Dict[str, Any]) -> None:
    """Emit a structured JSON log line."""
    payload = {"type": event_type, **data}
    logger.info(f"[{event_type}] {json.dumps(payload, ensure_ascii=False, default=str)}")


# Node decorator

def observe_node(node_name: str):
    """Wrap an async node with logging + Langfuse span."""
    def decorator(func):
        @wraps(func)
        async def wrapper(state: Dict[str, Any], *args, **kwargs):
            start = time.time()
            session_id = state.get("session_id") or "unknown"
            context = state.get("context", {})
            sid_short = session_id[:8] if session_id != "unknown" else "unknown"

            text = context.get("text", "")
            text_length = len(text) if text else 0

            log_event(f"{node_name.upper()}_START", {
                "session_id": sid_short,
                "text_length": text_length,
                "mode": context.get("mode", "unknown"),
                "language": context.get("language", "auto"),
                "task": context.get("task"),
            })

            span_cm = lf.start_span(
                name=f"node:{node_name}",
                input={"text_length": text_length, "mode": context.get("mode"), "task": context.get("task")},
            )
            span = None
            if span_cm is not None:
                try:
                    span = span_cm.__enter__()
                except Exception:
                    span_cm = None

            try:
                result = await func(state, *args, **kwargs)
                duration_ms = (time.time() - start) * 1000
                has_error = bool(result.get("error"))

                metrics = _extract_node_metrics(node_name, result)
                log_event(node_name.upper(), {
                    "session_id": sid_short,
                    "duration_ms": round(duration_ms, 2),
                    "success": not has_error,
                    **metrics,
                })

                if span is not None:
                    try:
                        span.update(output={"success": not has_error, "duration_ms": round(duration_ms, 2), **metrics})
                    except Exception:
                        pass
                if span_cm is not None:
                    span_cm.__exit__(None, None, None)

                return result

            except Exception as e:
                duration_ms = (time.time() - start) * 1000
                log_event(f"{node_name.upper()}_ERROR", {
                    "session_id": sid_short,
                    "duration_ms": round(duration_ms, 2),
                    "success": False,
                    "error": str(e),
                })
                if span is not None:
                    try:
                        span.update(output={"success": False, "error": str(e), "duration_ms": round(duration_ms, 2)})
                    except Exception:
                        pass
                if span_cm is not None:
                    span_cm.__exit__(type(e), e, e.__traceback__)
                raise

        return wrapper
    return decorator


def _extract_node_metrics(node_name: str, result: Dict[str, Any]) -> Dict[str, Any]:
    """Pull node-specific metrics from result dict."""
    metrics: Dict[str, Any] = {}

    if node_name == "doc_structure":
        doc = result.get("doc_structure_result")
        if isinstance(doc, dict):
            structure = doc.get("structure", [])
            metadata = doc.get("metadata", {})
            metrics["total_elements"] = len(structure)
            metrics["word_count"] = metadata.get("word_count", 0)
            type_counts: Dict[str, int] = {}
            for elem in structure:
                t = elem.get("type", "unknown")
                type_counts[t] = type_counts.get(t, 0) + 1
            metrics["element_types"] = type_counts

    elif node_name == "doc_topics":
        doc = result.get("doc_topics_result")
        if isinstance(doc, dict):
            topics = doc.get("topics", [])
            metrics["topics_count"] = len(topics)
            if topics:
                metrics["top_topic"] = topics[0].get("label", "unknown")
                metrics["top_score"] = topics[0].get("score", 0)

    elif node_name == "doc_deadlines":
        doc = result.get("doc_deadlines_result")
        if isinstance(doc, dict):
            deadlines = doc.get("deadlines", [])
            metadata = doc.get("metadata", {})
            metrics["total_deadlines"] = len(deadlines)
            metrics["has_deadlines"] = metadata.get("has_deadlines", False)
            metrics["urgency_summary"] = metadata.get("urgency_summary", {})

    elif node_name == "email_classify":
        doc = result.get("email_classify_result")
        if isinstance(doc, dict):
            metrics["importance"] = doc.get("importance", "unknown")
            metrics["score"] = doc.get("score", 0)
            metrics["category"] = doc.get("category", "unknown")

    elif node_name == "email_reply":
        doc = result.get("email_reply_result")
        if isinstance(doc, dict):
            replies = doc.get("replies", [])
            metrics["suggestion_count"] = len(replies)
            if replies:
                metrics["tones_generated"] = [r.get("tone", "unknown") for r in replies]
            metrics["classification_reused"] = doc.get("classification") is not None
            metrics["uses_fallback"] = doc.get("uses_fallback", False)

    elif node_name == "decision":
        metrics["route"] = result.get("route_key")
        needs_mcp = result.get("needs_mcp_tools", False)
        if needs_mcp:
            tools = result.get("mcp_tools_needed", [])
            if tools:
                metrics["route"] = tools[0].get("name", "unknown")
        elif not metrics["route"] and result.get("ready_for_response"):
            metrics["route"] = "response"

    elif node_name == "response":
        metrics["response_length"] = len(result.get("response", ""))

    return metrics


# Workflow tracking

class WorkflowTracker:
    """Track entire workflow execution with Langfuse root span."""

    def __init__(self, user_input: str, session_id: Optional[str] = None):
        self.user_input = user_input[:200]
        self.session_id = session_id
        self.start_time: Optional[float] = None
        self.nodes_executed: List[Dict[str, Any]] = []
        self.error: Optional[str] = None
        self._result: Optional[Dict[str, Any]] = None
        self._span_cm = None
        self._span = None

    def __enter__(self):
        self.start_time = time.time()

        self._span_cm = lf.start_trace_span(
            name="strowger-workflow",
            input={"message": self.user_input},
        )
        if self._span_cm is not None:
            try:
                self._span = self._span_cm.__enter__()
                lf.update_trace(
                    name="strowger-workflow",
                    session_id=self.session_id,
                    input={"message": self.user_input},
                )
            except Exception:
                self._span_cm = None

        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration_ms = (time.time() - self.start_time) * 1000
        if exc_type is not None:
            self.error = str(exc_val)

        log_event("WORKFLOW", {
            "session_id": self.session_id,
            "user_input": self.user_input,
            "total_duration_ms": round(duration_ms, 2),
            "nodes_count": len(self.nodes_executed),
            "nodes": self.nodes_executed,
            "success": self.error is None,
            **({"error": self.error} if self.error else {}),
        })

        response_text = ""
        if self._result:
            response_text = self._result.get("response", "")

        if self._span is not None:
            try:
                self._span.update(output={"response": response_text[:500] if response_text else ""})
                lf.update_trace(
                    output={"response": response_text[:500] if response_text else ""},
                    metadata={"status": "error" if self.error else "success", "duration_ms": round(duration_ms, 2)},
                )
            except Exception:
                pass

        if self._span_cm is not None:
            self._span_cm.__exit__(exc_type, exc_val, exc_tb)

        lf.flush()
        return False

    def add_node(self, node_name: str, duration_ms: float, **metadata):
        self.nodes_executed.append({
            "node": node_name,
            "duration_ms": round(duration_ms, 2),
            **metadata,
        })

    def set_result(self, result: Dict[str, Any]):
        self._result = result


# Decision tracking

class DecisionTracker:
    """Track routing decisions with Langfuse span."""

    def __init__(self, user_input: str, session_id: Optional[str] = None):
        self.user_input = user_input[:200]
        self.session_id = session_id
        self.start_time: Optional[float] = None
        self.method: Optional[str] = None
        self.route: Optional[str] = None
        self.confidence: Optional[float] = None
        self.extracted_params: Dict[str, Any] = {}
        self.original_query: Optional[str] = None
        self.enhanced_query: Optional[str] = None
        self.error: Optional[str] = None
        self.decision: Dict[str, Any] = {}
        self._span_cm = None
        self._span = None

    def __enter__(self):
        self.start_time = time.time()
        self._span_cm = lf.start_span(
            name="decision",
            input={"user_input": self.user_input},
        )
        if self._span_cm is not None:
            try:
                self._span = self._span_cm.__enter__()
            except Exception:
                self._span_cm = None
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration_ms = (time.time() - self.start_time) * 1000
        if exc_type is not None:
            self.error = str(exc_val)
            self.method = "error"

        data: Dict[str, Any] = {
            "session_id": self.session_id,
            "user_input": self.user_input,
            "method": self.method or "unknown",
            "route": self.route,
            "duration_ms": round(duration_ms, 2),
            "success": self.error is None,
        }
        if self.confidence is not None:
            data["confidence"] = self.confidence
        if self.extracted_params:
            data["extracted_params"] = self.extracted_params
        if self.original_query and self.enhanced_query and self.original_query != self.enhanced_query:
            data["query_enhancement"] = {
                "original": self.original_query,
                "enhanced": self.enhanced_query,
            }
        if self.error:
            data["error"] = self.error

        log_event("DECISION", data)

        if self._span is not None:
            try:
                self._span.update(output={
                    "method": self.method,
                    "route": self.route,
                    "confidence": self.confidence,
                    "success": self.error is None,
                })
            except Exception:
                pass
        if self._span_cm is not None:
            self._span_cm.__exit__(exc_type, exc_val, exc_tb)

        return False

    def set_method(self, method: str):
        self.method = method

    def set_route(self, route: str, confidence: Optional[float] = None):
        self.route = route
        self.confidence = confidence

    def set_params(self, params: Dict[str, Any]):
        self.extracted_params = params

    def set_tool(self, decision: Dict[str, Any]):
        self.decision = decision

    def track_query_enhancement(self, original: str, enhanced: str):
        self.original_query = original
        self.enhanced_query = enhanced

    def set_error(self, error: str):
        self.error = error
        self.method = "error"


# MCP tools tracking

class MCPToolsTracker:
    """Track MCP tool executions with Langfuse spans."""

    def __init__(self, session_id: Optional[str] = None):
        self.session_id = session_id
        self.start_time: Optional[float] = None
        self.tools_executed: List[Dict[str, Any]] = []
        self.error: Optional[str] = None
        self._span_cm = None
        self._span = None

    def __enter__(self):
        self.start_time = time.time()
        self._span_cm = lf.start_span(name="mcp_tools", input={"session_id": self.session_id})
        if self._span_cm is not None:
            try:
                self._span = self._span_cm.__enter__()
            except Exception:
                self._span_cm = None
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration_ms = (time.time() - self.start_time) * 1000
        if exc_type is not None:
            self.error = str(exc_val)

        all_success = self.error is None and all(t.get("success", False) for t in self.tools_executed)
        log_event("MCP_TOOLS", {
            "session_id": self.session_id,
            "total_duration_ms": round(duration_ms, 2),
            "tools_count": len(self.tools_executed),
            "tools": self.tools_executed,
            "success": all_success,
            **({"error": self.error} if self.error else {}),
        })

        if self._span is not None:
            try:
                self._span.update(output={
                    "tools_count": len(self.tools_executed),
                    "success": all_success,
                    "tools": [t.get("tool") for t in self.tools_executed],
                })
            except Exception:
                pass
        if self._span_cm is not None:
            self._span_cm.__exit__(exc_type, exc_val, exc_tb)

        return False

    @contextmanager
    def track_tool(self, tool_name: str, arguments: Optional[Dict] = None):
        tracker = _ToolExecutionTracker(tool_name, arguments or {})
        with tracker:
            yield tracker
        self.tools_executed.append(tracker.get_summary())


class _ToolExecutionTracker:
    """Track a single tool execution."""

    def __init__(self, tool_name: str, arguments: Dict[str, Any]):
        self.tool_name = tool_name
        self.arguments = arguments
        self.start_time: Optional[float] = None
        self.result: Optional[str] = None
        self.success: bool = False
        self.error: Optional[str] = None
        self._span_cm = None
        self._span = None

    def __enter__(self):
        self.start_time = time.time()
        self._span_cm = lf.start_span(
            name=f"tool:{self.tool_name}",
            input={"arguments": self.arguments},
        )
        if self._span_cm is not None:
            try:
                self._span = self._span_cm.__enter__()
            except Exception:
                self._span_cm = None
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self.error = str(exc_val)
            self.success = False

        if self._span is not None:
            try:
                self._span.update(output={
                    "success": self.success,
                    "result_length": len(self.result) if self.result else 0,
                    **({"error": self.error} if self.error else {}),
                })
            except Exception:
                pass
        if self._span_cm is not None:
            self._span_cm.__exit__(exc_type, exc_val, exc_tb)

        return False

    def set_result(self, result: Any, success: bool = True):
        self.result = str(result)[:500] if result else None
        self.success = success

    def get_summary(self) -> Dict[str, Any]:
        duration_ms = (time.time() - self.start_time) * 1000 if self.start_time else 0
        return {
            "tool": self.tool_name,
            "duration_ms": round(duration_ms, 2),
            "success": self.success,
            "result_length": len(self.result) if self.result else 0,
            **({"error": self.error} if self.error else {}),
        }


# Response tracking

class ResponseTracker:
    """Track LLM response generation with Langfuse span."""

    def __init__(self, model: str, has_tool_results: bool = False, session_id: Optional[str] = None):
        self.model = model
        self.has_tool_results = has_tool_results
        self.session_id = session_id
        self.start_time: Optional[float] = None
        self.response_length: int = 0
        self.error: Optional[str] = None
        self._span_cm = None
        self._span = None

    def __enter__(self):
        self.start_time = time.time()
        self._span_cm = lf.start_span(
            name="response",
            input={"model": self.model, "has_tool_results": self.has_tool_results},
        )
        if self._span_cm is not None:
            try:
                self._span = self._span_cm.__enter__()
            except Exception:
                self._span_cm = None
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration_ms = (time.time() - self.start_time) * 1000
        if exc_type is not None:
            self.error = str(exc_val)

        log_event("RESPONSE", {
            "session_id": self.session_id,
            "model": self.model,
            "has_tool_results": self.has_tool_results,
            "response_length": self.response_length,
            "duration_ms": round(duration_ms, 2),
            "success": self.error is None,
            **({"error": self.error} if self.error else {}),
        })

        if self._span is not None:
            try:
                self._span.update(output={
                    "response_length": self.response_length,
                    "success": self.error is None,
                })
            except Exception:
                pass
        if self._span_cm is not None:
            self._span_cm.__exit__(exc_type, exc_val, exc_tb)

        return False

    def set_response(self, response_content: str):
        self.response_length = len(response_content) if response_content else 0


# HTTP middleware

class RequestLogger:
    """ASGI middleware for HTTP request/response logging."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.time()
        path = scope.get("path", "")
        method = scope.get("method", "")
        status_code = 0

        async def send_wrapper(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message.get("status", 0)
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration_ms = (time.time() - start) * 1000
            if path not in ("/", "/health", "/docs", "/openapi.json"):
                log_event("HTTP", {
                    "method": method,
                    "path": path,
                    "status_code": status_code,
                    "duration_ms": round(duration_ms, 2),
                })


# Shortcuts

@contextmanager
def track_mcp_execution(session_id: Optional[str] = None):
    tracker = MCPToolsTracker(session_id)
    with tracker:
        yield tracker


@contextmanager
def track_response_generation(model: str, has_tool_results: bool = False, session_id: Optional[str] = None):
    tracker = ResponseTracker(model, has_tool_results, session_id)
    with tracker:
        yield tracker


# Backward-compat aliases
log_decision = None
log_decision_simple = None
track_decision = DecisionTracker
