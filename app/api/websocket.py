from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.core.orchestrator import Orchestrator
from app.services.websocket.manager import ConnectionManager
from app.services.websocket.handler import WebSocketHandler
from app.utils.logger import get_logger

logger = get_logger(__name__)

websocket_router = APIRouter()

def get_orchestrator() -> Orchestrator:
    from app.core.orchestrator import get_orchestrator_instance
    return get_orchestrator_instance()

def get_connection_manager() -> ConnectionManager:
    from app.services.websocket.manager import get_manager_instance
    return get_manager_instance()

@websocket_router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time communication.
    
    TODO: Add authentication, rate limiting, message validation
    """
    orchestrator = get_orchestrator()
    manager = get_connection_manager()
    handler = WebSocketHandler(orchestrator, manager)
    
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            await handler.handle_message(websocket, data)
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)
