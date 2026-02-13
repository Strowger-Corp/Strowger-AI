"""Unified observability — structured JSON logging + tree output + Langfuse tracing."""

import json
import time
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from functools import wraps
from typing import Any, Dict, List, Optional
from contextlib import contextmanager

from app.utils.logger import get_logger, tree_log
from app.utils import langfuse_integration as lf

logger = get_logger(__name__)


# ─── Request context (ContextVar) ────────────────────────────────────────────

@dataclass
class _NodeEntry:
    """A single node's data in the execution tree."""
    name: str
    duration_ms: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)
    children: List[Any] = field(default_factory=list)
    sequence: int = 0


@dataclass
class _RequestContext:
    """Per-request state accumulated during workflow execution."""
    request_id: str
    user_input: str = ""
    nodes: List[str] = field(default_factory=list)
    _seq_counter: int = 0

    def next_seq(self) -> int:
        self._seq_counter += 1
        return self._seq_counter

    def add_node_name(self, name: str):
        self.nodes.append(name)


_request_ctx: ContextVar[Optional[_RequestContext]] = ContextVar("_request_ctx", default=None)


def init_request_context(user_input: str) -> str:
    """Initialize a new request context. Returns the generated REQ-xxxxxx id."""
    req_id = uuid.uuid4().hex[:6]
    ctx = _RequestContext(request_id=req_id, user_input=user_input[:200])
    _request_ctx.set(ctx)
    return req_id


def get_request_id() -> str:
    """Get the current request_id, or 'no-req' if outside a workflow."""
    ctx = _request_ctx.get(None)
    return ctx.request_id if ctx else "no-req"


def _get_ctx() -> Optional[_RequestContext]:
    """Get the current request context, or None."""
    return _request_ctx.get(None)


# ─── Per-block tree emission ─────────────────────────────────────────────────

_SEP_DOUBLE = "\u2550" * 40  # ═ for WORKFLOW-START/END
_SEP_SINGLE = "\u2500" * 40  # ─ for NODE headers


def _ts() -> str:
    """Current timestamp in [YYYY-MM-DD HH:MM:SS.mmm] format."""
    now = datetime.now()
    return now.strftime("[%Y-%m-%d %H:%M:%S.") + f"{now.microsecond // 1000:03d}]"


def _build_children_lines(items: List[str]) -> List[str]:
    """Build a children block with proper ├─/└─ branching."""
    if not items:
        return []
    lines = []
    for i, item in enumerate(items):
        is_last = (i == len(items) - 1)
        branch = "\u2514\u2500" if is_last else "\u251c\u2500"  # └─ or ├─
        lines.append(f"{branch} {item}")
    return lines


def _emit_block(tag: str, details: List[tuple], children: Optional[List[Dict]] = None) -> str:
    """Build and emit a single log block. Returns the formatted string.

    Args:
        tag: Header line (e.g. "[2026-...] [REQ-abc] [NODE:decision] ───...")
        details: List of (key, value) pairs for ├─ / └─ lines
        children: Optional sub-operation dicts with 'lines' key for │  ├─ nesting
    """
    lines: List[str] = [tag]

    all_items = list(details)
    has_children = bool(children)

    for i, (key, val) in enumerate(all_items):
        is_last = (i == len(all_items) - 1) and not has_children
        branch = "\u2514\u2500" if is_last else "\u251c\u2500"  # └─ or ├─
        lines.append(f"{branch} {key}: {val}")

    if children:
        for ci, child in enumerate(children):
            child_lines = child.get("lines", [])
            is_last_child_group = (ci == len(children) - 1)
            for li, line in enumerate(child_lines):
                lines.append(f"\u2502  {line}")  # │  prefix
            # After children, add Result and Duration if present
        # Result and Duration come after children in details — handled by caller

    text = "\n".join(lines)
    tree_log(text)
    tree_log("")  # blank line separator
    return text


def emit_workflow_start(req_id: str, message: str, session_id: Optional[str] = None) -> str:
    """Emit [WORKFLOW-START] block."""
    tag = f"{_ts()} [REQ-{req_id}] [WORKFLOW-START] {_SEP_DOUBLE}"
    details = [
        ("Endpoint", "POST /process"),
        ("User Message", f'"{message}"'),
    ]
    if session_id:
        details.append(("Session ID", session_id))
    return _emit_block(tag, details)


def emit_workflow_end(req_id: str, success: bool, duration_ms: float,
                      nodes_list: List[str]) -> str:
    """Emit [WORKFLOW-END] block."""
    status = "SUCCESS" if success else "FAILED"
    tag = f"{_ts()} [REQ-{req_id}] [WORKFLOW-END] {_SEP_DOUBLE}"
    chain = " \u2192 ".join(nodes_list) if nodes_list else "none"  # →
    details = [
        ("Status", status),
        ("Total Duration", f"{round(duration_ms)}ms"),
        ("Nodes Executed", chain),
    ]
    if success:
        details.append(("Response sent to client", ""))
    return _emit_block(tag, details)


def emit_node_block(req_id: str, node_name: str, details: List[tuple],
                    children_blocks: Optional[List[List[str]]] = None) -> str:
    """Emit a [NODE:name] block with optional nested sub-operations.

    Args:
        req_id: Request ID
        node_name: Node name (input, decision, mcp, response, etc.)
        details: List of (key, value) pairs. "__children__" markers indicate where to insert children blocks.
        children_blocks: Optional list of sub-operation line lists for │  nesting. Each "__children__" marker consumes the next list.
    """
    tag = f"{_ts()} [REQ-{req_id}] [NODE:{node_name}] {_SEP_SINGLE}"
    lines: List[str] = [tag]

    cblocks = children_blocks or []
    child_idx = 0

    # Find the last non-children detail index (for └─ vs ├─)
    real_indices = [i for i, (k, v) in enumerate(details) if k != "__children__"]
    last_real_idx = real_indices[-1] if real_indices else -1

    for i, (key, val) in enumerate(details):
        if key == "__children__":
            # Insert the next children block
            if child_idx < len(cblocks):
                for line in cblocks[child_idx]:
                    lines.append(f"\u2502  {line}")  # │  prefix
                child_idx += 1
            continue

        # Determine if this is the last real detail
        is_last = (i == last_real_idx)
        branch = "\u2514\u2500" if is_last else "\u251c\u2500"
        if val != "" and val is not None:
            lines.append(f"{branch} {key}: {val}")
        else:
            lines.append(f"{branch} {key}")

    text = "\n".join(lines)
    tree_log(text)
    tree_log("")  # blank line separator
    return text


# ─── Rich tree builders for specific node types ──────────────────────────────

def _build_doc_topics_tree(state, result, duration_ms):
    """Build rich tree data for doc_topics node."""
    context = state.get("context", {})
    config = state.get("config", {})
    llm_config = config.get("llm", {})

    text = context.get("text", "")
    text_length = len(text) if text else 0
    provider = llm_config.get("provider", "unknown")
    model = llm_config.get("model", "unknown")

    details = [
        ("Entering", "DocTopicsNode"),
        ("Document length", f"{text_length} characters"),
        ("Analyzing with LLM...", ""),
        ("__children__", ""),  # Marker for LLM details
    ]

    # LLM sub-operations
    llm_lines = _build_children_lines([
        f"[LLM] Provider: {provider}",
        f"[LLM] Model: {model}",
        "[LLM] Sending prompt...",
        f"[LLM] Response received (~{round(duration_ms/1000, 1)}s)",
    ])
    children_blocks = [llm_lines]

    # Extract topics if available
    doc_result = result.get("doc_topics_result")
    if isinstance(doc_result, dict):
        topics = doc_result.get("topics", [])
        if topics:
            details.append(("Extracted topics:", ""))
            details.append(("__children__", ""))  # Marker for topics
            topic_items = []
            for i, t in enumerate(topics, 1):
                label = t.get("label", "unknown")
                score = t.get("score", 0)
                topic_items.append(f"Topic {i}: {label} (confidence: {score})")
            children_blocks.append(_build_children_lines(topic_items))

    details.append(("Duration", f"{round(duration_ms)}ms"))
    return details, children_blocks


def _build_doc_structure_tree(state, result, duration_ms):
    """Build rich tree data for doc_structure node."""
    context = state.get("context", {})
    config = state.get("config", {})
    llm_config = config.get("llm", {})

    text = context.get("text", "")
    text_length = len(text) if text else 0
    provider = llm_config.get("provider", "unknown")
    model = llm_config.get("model", "unknown")

    details = [
        ("Entering", "DocStructureNode"),
        ("Document length", f"{text_length} characters"),
        ("Analyzing with LLM...", ""),
        ("__children__", ""),
    ]

    llm_lines = _build_children_lines([
        f"[LLM] Provider: {provider}",
        f"[LLM] Model: {model}",
        "[LLM] Sending prompt...",
        f"[LLM] Response received (~{round(duration_ms/1000, 1)}s)",
    ])
    children_blocks = [llm_lines]

    # Extract structure summary
    doc_result = result.get("doc_structure_result")
    if isinstance(doc_result, dict):
        structure = doc_result.get("structure", [])
        metadata = doc_result.get("metadata", {})
        if structure:
            details.append(("Extracted structure:", ""))
            details.append(("__children__", ""))
            # Group by type
            type_counts = {}
            for elem in structure:
                t = elem.get("type", "unknown")
                type_counts[t] = type_counts.get(t, 0) + 1
            struct_items = []
            for t, count in type_counts.items():
                struct_items.append(f"{t}: {count} element(s)")
            total = metadata.get("total_elements", len(structure))
            words = metadata.get("word_count", 0)
            struct_items.append(f"Total: {total} elements, {words} words")
            children_blocks.append(_build_children_lines(struct_items))

    details.append(("Duration", f"{round(duration_ms)}ms"))
    return details, children_blocks


def _build_error_handler_tree(state, result, duration_ms):
    """Build rich tree data for error_handler node."""
    error = state.get("error", "unknown error")
    error_str = str(error)

    # Categorize error
    if "credentials" in error_str.lower() or "FileNotFound" in error_str:
        category = "CONFIGURATION_ERROR"
    elif "timeout" in error_str.lower():
        category = "TIMEOUT_ERROR"
    elif "api" in error_str.lower() or "key" in error_str.lower():
        category = "API_ERROR"
    else:
        category = "RUNTIME_ERROR"

    details = [
        ("Entering", "ErrorNode"),
        ("Error", error_str),
        ("Creating user-friendly error message", ""),
        ("Error category", category),
        ("Duration", f"{round(duration_ms)}ms"),
    ]
    return details, None


def _build_input_tree(state, result, duration_ms):
    """Build tree data for process_input node."""
    messages = state.get("messages", [])
    input_length = 0
    if messages:
        last_msg = messages[-1]
        if hasattr(last_msg, "content"):
            input_length = len(last_msg.content)

    details = [
        ("Entering", "InputNode"),
        ("Action", "Validating and preparing state"),
        ("Input length", f"{input_length} characters"),
        ("Duration", f"{round(duration_ms)}ms"),
    ]
    return details, None


# Dispatcher
_RICH_TREE_BUILDERS = {
    "doc_topics": _build_doc_topics_tree,
    "doc_structure": _build_doc_structure_tree,
    "error_handler": _build_error_handler_tree,
    "process_input": _build_input_tree,
}


def _build_rich_node_tree(node_name, state, result, duration_ms):
    """Build rich tree details + children for known nodes, fallback to basic for others."""
    builder = _RICH_TREE_BUILDERS.get(node_name)
    if builder:
        return builder(state, result, duration_ms)

    # Fallback: basic format
    metrics = _extract_node_metrics(node_name, result)
    details = [("Entering", f"{node_name.title()}Node")]
    details.extend([(k, v) for k, v in metrics.items()])
    details.append(("Duration", f"{round(duration_ms)}ms"))
    return details, None


# ─── Structured JSON logging ─────────────────────────────────────────────────

def log_event(event_type: str, data: Dict[str, Any]) -> None:
    """Emit a structured JSON log line."""
    payload = {"type": event_type, **data}
    logger.info(f"[{event_type}] {json.dumps(payload, ensure_ascii=False, default=str)}")


# ─── Node decorator ──────────────────────────────────────────────────────────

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

                # Emit tree block immediately
                ctx = _get_ctx()
                if ctx is not None:
                    ctx.add_node_name(node_name)
                    details, children = _build_rich_node_tree(node_name, state, result, duration_ms)
                    emit_node_block(ctx.request_id, node_name, details, children_blocks=children)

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

                # Emit error tree block
                ctx = _get_ctx()
                if ctx is not None:
                    ctx.add_node_name(node_name)
                    emit_node_block(ctx.request_id, node_name, [
                        ("Error", str(e)),
                        ("Duration", f"{round(duration_ms)}ms"),
                    ])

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


# ─── Workflow tracking ────────────────────────────────────────────────────────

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
        self.request_id: Optional[str] = None

    def __enter__(self):
        self.request_id = init_request_context(self.user_input)
        self.start_time = time.time()

        # Emit WORKFLOW-START immediately
        emit_workflow_start(self.request_id, self.user_input, self.session_id)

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

        # Emit WORKFLOW-END
        ctx = _get_ctx()
        nodes_list = ctx.nodes if ctx else []
        emit_workflow_end(
            self.request_id, self.error is None, duration_ms, nodes_list
        )
        if ctx is not None:
            _request_ctx.set(None)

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


# ─── Decision tracking ────────────────────────────────────────────────────────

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
        # Langfuse prompt tracing
        self._llm_prompt: Optional[List[Dict[str, str]]] = None
        self._llm_response: Optional[str] = None
        self._llm_model: Optional[str] = None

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

        # Emit tree block immediately
        ctx = _get_ctx()
        if ctx is not None:
            ctx.add_node_name("decision")
            details: List[tuple] = [("Entering", "DecisionNode")]
            # Special handling for keyword_fallback method
            if self.method == "keyword_fallback" and "keywords_detected" in self.extracted_params:
                kw_list = self.extracted_params["keywords_detected"]
                details.append(("Keywords detected", str(kw_list)))
            elif self.method:
                details.append(("Routing method", self.method))
            if self.route:
                details.append(("Routing decision", str(self.route).upper()))
                details.append(("Next node", f"mcp_{self.route}" if self.route not in ("response", "doc_topics", "doc_structure") else self.route))
            if self.confidence is not None:
                details.append(("Confidence", self.confidence))
            if self.extracted_params:
                for k, v in self.extracted_params.items():
                    if k != "keywords_detected":  # Skip keywords_detected (already shown)
                        details.append((k, v))
            if self.error:
                details.append(("Error", self.error))
            details.append(("Duration", f"{round(duration_ms)}ms"))
            emit_node_block(ctx.request_id, "decision", details)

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
            # Log LLM generation (prompt → completion) if captured
            if self._llm_prompt is not None:
                lf.log_generation_on_span(
                    self._span,
                    name="decision-llm-routing",
                    model=self._llm_model,
                    input=self._llm_prompt,
                    output=self._llm_response,
                    metadata={"route": self.route, "confidence": self.confidence},
                )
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

    def set_llm_interaction(self, prompt_messages: List[Dict[str, str]],
                            raw_response: str, model: str):
        """Store the LLM prompt/response for Langfuse generation tracing."""
        self._llm_prompt = prompt_messages
        self._llm_response = raw_response
        self._llm_model = model

    def track_query_enhancement(self, original: str, enhanced: str):
        self.original_query = original
        self.enhanced_query = enhanced

    def set_error(self, error: str):
        self.error = error
        self.method = "error"


# ─── MCP tools tracking ──────────────────────────────────────────────────────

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

        # Emit tree block with sub-operations
        ctx = _get_ctx()
        if ctx is not None:
            ctx.add_node_name("mcp")
            details: List[tuple] = [("Entering", "MCPNode")]

            # Build children blocks (sub-operations per tool)
            children_blocks: List[List[str]] = []
            for t in self.tools_executed:
                tool_name = t.get("tool", "unknown")
                child_lines = [
                    f"\u251c\u2500 [MCP] Executing {tool_name}...",
                ]
                if t.get("success"):
                    rl = t.get("result_length", 0)
                    child_lines.append(f"\u2514\u2500 [MCP] Result: {rl} chars")
                else:
                    error_msg = t.get("error", "unknown")
                    child_lines.append(f"\u251c\u2500 [MCP] \u26a0 ERROR: {error_msg}")  # ⚠
                    # Extract error type
                    error_type = error_msg.split(":")[0] if ":" in error_msg else "Error"
                    child_lines.append(f"\u2514\u2500 [MCP] Error type: {error_type}")
                children_blocks.append(child_lines)

            if self.tools_executed:
                first_tool = self.tools_executed[0]
                tool_name = first_tool.get("tool", "unknown")
                details.append(("Tool", tool_name))
                # Extract action from tool name (calendar_create → create, web_search → search)
                action = tool_name.split("_", 1)[-1] if "_" in tool_name else tool_name
                details.append(("Action", action))
                # Marker for children insertion
                details.append(("__children__", ""))
            else:
                details.append(("__children__", ""))

            result_msg = f"Success - {len(self.tools_executed)} tool(s) executed" if all_success else f"Failed: {self.error}"
            details.append(("Result", result_msg))
            details.append(("Duration", f"{round(duration_ms)}ms"))

            emit_node_block(ctx.request_id, "mcp", details,
                            children_blocks=children_blocks if children_blocks else None)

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


# ─── Response tracking ────────────────────────────────────────────────────────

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
        # Langfuse prompt tracing
        self._llm_prompt: Optional[List[Dict[str, str]]] = None
        self._llm_response: Optional[str] = None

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

        # Emit tree block immediately
        ctx = _get_ctx()
        if ctx is not None:
            ctx.add_node_name("response")
            details: List[tuple] = [
                ("Entering", "ResponseNode"),
                ("Model", self.model),
                ("Has tool results", self.has_tool_results),
                ("Response length", f"{self.response_length} chars"),
            ]
            if self.error:
                details.append(("Error", self.error))
            details.append(("Duration", f"{round(duration_ms)}ms"))
            emit_node_block(ctx.request_id, "response", details)

        if self._span is not None:
            try:
                self._span.update(output={
                    "response_length": self.response_length,
                    "success": self.error is None,
                })
            except Exception:
                pass
            # Log LLM generation (prompt → completion) if captured
            if self._llm_prompt is not None:
                lf.log_generation_on_span(
                    self._span,
                    name="response-llm-generation",
                    model=self.model,
                    input=self._llm_prompt,
                    output=self._llm_response,
                    metadata={"has_tool_results": self.has_tool_results},
                )
        if self._span_cm is not None:
            self._span_cm.__exit__(exc_type, exc_val, exc_tb)

        return False

    def set_response(self, response_content: str):
        self.response_length = len(response_content) if response_content else 0

    def set_llm_interaction(self, prompt_messages: List[Dict[str, str]],
                            raw_response: str):
        """Store the LLM prompt/response for Langfuse generation tracing."""
        self._llm_prompt = prompt_messages
        self._llm_response = raw_response


# ─── HTTP middleware ──────────────────────────────────────────────────────────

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


# ─── Shortcuts ────────────────────────────────────────────────────────────────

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
