import logging
import sys
from typing import Optional

_loggers = {}

def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    if name in _loggers:
        return _loggers[name]
    
    logger = logging.getLogger(name)
    logger.setLevel(level)
    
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

# FIX: Create a default 'logger' instance that can be imported directly
logger = get_logger("app")