import logging
import os
import sys
from typing import Optional

_loggers = {}

def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    if name in _loggers:
        return _loggers[name]
    
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setLevel(level)
        
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    
    _loggers[name] = logger
    return logger

# Default logger for direct import
logger = get_logger("app")


# ─── Tree-style log output (separate from structured JSON logs) ───

_TREE_ENABLED = os.getenv("TREE_LOG_ENABLED", "true").lower() in ("1", "true", "yes")

_tree_logger_instance = None


def get_tree_logger() -> logging.Logger:
    """Dedicated logger for tree-formatted output. No timestamps, no prefixes."""
    global _tree_logger_instance
    if _tree_logger_instance is not None:
        return _tree_logger_instance
    _tree_logger_instance = logging.getLogger("strowger.tree")
    _tree_logger_instance.setLevel(logging.INFO)
    _tree_logger_instance.propagate = False
    if not _tree_logger_instance.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter("%(message)s"))
        _tree_logger_instance.addHandler(handler)
    return _tree_logger_instance


def tree_log(text: str) -> None:
    """Write pre-formatted tree text to stderr. No-op if TREE_LOG_ENABLED is false."""
    if not _TREE_ENABLED:
        return
    get_tree_logger().info(text)