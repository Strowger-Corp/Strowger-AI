"""WebSocket helpers placeholder."""
from fastapi import APIRouter

websocket_router = APIRouter(prefix="/ws", tags=["websocket"])

def handle_message(msg: dict):
    # no-op placeholder
    return {"received": True, "msg": msg}

__all__ = ["websocket_router", "handle_message"]
