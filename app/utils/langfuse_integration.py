"""Langfuse integration (v3 SDK) — auto-tracing for all LLM calls."""

import os
from typing import Any, Optional

from app.utils.logger import get_logger

logger = get_logger(__name__)

# Singleton client
_langfuse_client = None
_langfuse_available: Optional[bool] = None


def _is_configured() -> bool:
    return bool(
        os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")
    )


def get_langfuse():
    """Get or create the singleton Langfuse client. Returns None if unavailable."""
    global _langfuse_client, _langfuse_available

    if _langfuse_available is False:
        return None

    if _langfuse_client is not None:
        return _langfuse_client

    if not _is_configured():
        _langfuse_available = False
        logger.info("Langfuse not configured (missing LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY)")
        return None

    try:
        from langfuse import Langfuse

        _langfuse_client = Langfuse()
        _langfuse_available = True
        logger.info("Langfuse client initialized")
        return _langfuse_client
    except ImportError:
        _langfuse_available = False
        logger.info("langfuse package not installed — tracing disabled")
        return None
    except Exception as e:
        _langfuse_available = False
        logger.warning(f"Langfuse init failed: {e}")
        return None


# Trace / Span lifecycle

def start_trace_span(
    name: str = "strowger-workflow",
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    input: Optional[dict] = None,
    metadata: Optional[dict] = None,
):
    """Open a root span as the current Langfuse context. Returns context-manager or None."""
    client = get_langfuse()
    if client is None:
        return None

    try:
        cm = client.start_as_current_span(
            name=name,
            input=input or {},
            metadata=metadata or {},
        )
        return cm
    except Exception as e:
        logger.warning(f"Failed to start Langfuse trace span: {e}")
        return None


def update_trace(
    name: Optional[str] = None,
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    input: Optional[dict] = None,
    output: Optional[dict] = None,
    metadata: Optional[dict] = None,
    tags: Optional[list] = None,
):
    """Update the current trace with metadata. Must be called within an active span."""
    client = get_langfuse()
    if client is None:
        return

    try:
        kwargs = {}
        if name is not None:
            kwargs["name"] = name
        if session_id is not None:
            kwargs["session_id"] = session_id
        if user_id is not None:
            kwargs["user_id"] = user_id
        if input is not None:
            kwargs["input"] = input
        if output is not None:
            kwargs["output"] = output
        if metadata is not None:
            kwargs["metadata"] = metadata
        if tags is not None:
            kwargs["tags"] = tags
        if kwargs:
            client.update_current_trace(**kwargs)
    except Exception as e:
        logger.debug(f"Failed to update Langfuse trace: {e}")


def start_span(
    name: str,
    input: Optional[dict] = None,
    metadata: Optional[dict] = None,
):
    """Create a sub-span under the current context. Returns context-manager or None."""
    client = get_langfuse()
    if client is None:
        return None

    try:
        return client.start_as_current_span(
            name=name,
            input=input or {},
            metadata=metadata or {},
        )
    except Exception as e:
        logger.debug(f"Failed to create Langfuse span: {e}")
        return None


def create_event(name: str, input: Optional[dict] = None):
    """Log a discrete event (no duration) under the current trace."""
    client = get_langfuse()
    if client is None:
        return

    try:
        client.create_event(name=name, input=input or {})
    except Exception as e:
        logger.debug(f"Failed to create Langfuse event: {e}")


# LLM generation tracing

def log_generation_on_span(
    span,
    name: str,
    model: Optional[str] = None,
    input: Optional[Any] = None,
    output: Optional[Any] = None,
    metadata: Optional[dict] = None,
) -> None:
    """Create a Langfuse generation (LLM call trace) as a child of the given span.

    Args:
        span: A Langfuse StatefulSpanClient (from start_as_current_span). None is safe.
        name: Name of the generation (e.g. "decision-llm-routing").
        model: LLM model name.
        input: Prompt messages sent to the LLM.
        output: Raw LLM response.
        metadata: Optional extra metadata.
    """
    if span is None:
        return
    try:
        gen = span.generation(
            name=name,
            model=model,
            input=input,
            output=output,
            metadata=metadata or {},
        )
        if hasattr(gen, "end"):
            gen.end()
    except Exception as e:
        logger.debug(f"Failed to log Langfuse generation: {e}")


# LangChain callback

def get_current_callbacks() -> list:
    """Return Langfuse CallbackHandler list for LangChain. Empty if unavailable."""
    client = get_langfuse()
    if client is None:
        return []

    try:
        from langfuse.langchain import CallbackHandler
        return [CallbackHandler()]
    except ImportError:
        return []
    except Exception as e:
        logger.debug(f"Failed to create Langfuse CallbackHandler: {e}")
        return []


# Shutdown

def flush():
    """Flush pending Langfuse events."""
    client = get_langfuse()
    if client is not None:
        try:
            client.flush()
        except Exception:
            pass


def shutdown():
    """Shutdown the Langfuse client."""
    client = get_langfuse()
    if client is not None:
        try:
            client.shutdown()
        except Exception:
            pass
