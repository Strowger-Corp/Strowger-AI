"""
Observability utilities for node execution tracking.
Provides decorators for automatic logging and monitoring.
"""
import time
from functools import wraps
from typing import Any, Dict

from app.utils.logger import get_logger

logger = get_logger(__name__)


def observe_node(node_name: str):
    """
    Decorator to add observability to node functions.

    Logs:
    - Node start (session_id, context info)
    - Node completion (duration, success/error)
    - Exceptions with duration

    Usage:
        @observe_node("doc_structure")
        async def doc_structure_node(state: AgentState):
            ...

    Args:
        node_name: Name of the node for logging

    Returns:
        Decorated async function
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(state: Dict[str, Any], *args, **kwargs):
            start_time = time.time()
            session_id = state.get("session_id") or "unknown"
            context = state.get("context", {})

            # Extract context info for logging
            text = context.get("text", "")
            text_length = len(text) if text else 0
            task = context.get("task")
            mode = context.get("mode", "unknown")
            language = context.get("language", "auto")

            logger.info(
                f"[{node_name}] START (session={session_id[:8] if session_id != 'unknown' else 'unknown'}, "
                f"text_length={text_length}, mode={mode}, language={language})",
                extra={
                    "node": node_name,
                    "session_id": session_id,
                    "text_length": text_length,
                    "task": task,
                    "mode": mode,
                    "language": language
                }
            )

            try:
                # Execute node
                result = await func(state, *args, **kwargs)

                # Calculate duration
                duration_ms = (time.time() - start_time) * 1000

                # Check if result has error
                has_error = bool(result.get("error"))
                status = "ERROR" if has_error else "SUCCESS"

                # Extract result metrics (node-specific)
                metrics = {}
                if not has_error:
                    # doc_structure metrics
                    if node_name == "doc_structure" and "doc_structure_result" in result:
                        doc_result = result["doc_structure_result"]
                        if isinstance(doc_result, dict):
                            structure = doc_result.get("structure", [])
                            metadata = doc_result.get("metadata", {})
                            metrics["total_elements"] = len(structure)
                            metrics["word_count"] = metadata.get("word_count", 0)
                            # Count by type
                            type_counts = {}
                            for elem in structure:
                                elem_type = elem.get("type", "unknown")
                                type_counts[elem_type] = type_counts.get(elem_type, 0) + 1
                            metrics["element_types"] = type_counts

                    # doc_topics metrics
                    elif node_name == "doc_topics" and "doc_topics_result" in result:
                        doc_result = result["doc_topics_result"]
                        if isinstance(doc_result, dict):
                            topics = doc_result.get("topics", [])
                            metrics["topics_count"] = len(topics)
                            if topics:
                                metrics["top_topic"] = topics[0].get("label", "unknown")
                                metrics["top_score"] = topics[0].get("score", 0)

                # Build log message with metrics
                metrics_str = ""
                if metrics:
                    if "total_elements" in metrics:
                        metrics_str = f", elements={metrics['total_elements']}"
                        if "element_types" in metrics:
                            types = metrics["element_types"]
                            metrics_str += f" (h={types.get('heading', 0)}, p={types.get('paragraph', 0)}, l={types.get('list', 0)}, q={types.get('quote', 0)})"
                    elif "topics_count" in metrics:
                        metrics_str = f", topics={metrics['topics_count']}"
                        if "top_topic" in metrics:
                            metrics_str += f", top={metrics['top_topic']}"

                logger.info(
                    f"[{node_name}] {status} (duration={duration_ms:.0f}ms{metrics_str})",
                    extra={
                        "node": node_name,
                        "session_id": session_id,
                        "duration_ms": duration_ms,
                        "status": status,
                        "has_error": has_error,
                        **metrics
                    }
                )

                return result

            except Exception as e:
                # Log exception with duration
                duration_ms = (time.time() - start_time) * 1000

                logger.error(
                    f"[{node_name}] EXCEPTION (duration={duration_ms:.0f}ms): {e}",
                    extra={
                        "node": node_name,
                        "session_id": session_id,
                        "duration_ms": duration_ms,
                        "error": str(e)
                    },
                    exc_info=True
                )
                raise

        return wrapper
    return decorator
