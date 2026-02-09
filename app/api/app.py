"""FastAPI application instance for Strowger AI.

This module re-exports the main app for easier access.
Usage: uvicorn app.api.app:app --reload
"""

from app.main import app

__all__ = ["app"]
