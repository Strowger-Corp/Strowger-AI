import json
from typing import Dict, Any
from fastapi import WebSocket
from app.core.orchestrator import Orchestrator
from .manager import ConnectionManager
from app.utils.logger import get_logger

logger = get_logger(__name__)

class WebSocketHandler:
    """
    Handle WebSocket messages.
    
    TODO: Implement message handling:
    - Parse different message types
    - Route to appropriate handlers
    - Format responses
    """
    def __init__(self, orchestrator: Orchestrator, manager: ConnectionManager):
        self.orchestrator = orchestrator
        self.manager = manager
    
    async def handle_message(self, websocket: WebSocket, message: str):
        """
        Handle incoming WebSocket message.
        
        TODO: Add message validation, authentication
        """
        try:
            data = json.loads(message)
            message_type = data.get("type", "message")
            
            if message_type == "message":
                await self._handle_user_message(websocket, data)
            elif message_type == "stream":
                await self._handle_stream_request(websocket, data)
            elif message_type == "ping":
                await self._handle_ping(websocket)
            else:
                await self._send_error(websocket, f"Unknown message type: {message_type}")
        
        except json.JSONDecodeError:
            await self._send_error(websocket, "Invalid JSON format")
        except Exception as e:
            logger.error(f"Handler error: {e}")
            await self._send_error(websocket, str(e))
    
    async def _handle_user_message(self, websocket: WebSocket, data: Dict[str, Any]):
        """Handle regular message."""
        input_data = {
            "message": data.get("message", ""),
            "context": data.get("context", {}),
            "session_id": data.get("session_id")
        }
        
        await self.manager.send_message(websocket, {
            "type": "status",
            "status": "processing"
        })
        
        result = await self.orchestrator.process(input_data)
        
        await self.manager.send_message(websocket, {
            "type": "response",
            "data": result
        })
    
    async def _handle_stream_request(self, websocket: WebSocket, data: Dict[str, Any]):
        """Handle streaming request."""
        input_data = {
            "message": data.get("message", ""),
            "context": data.get("context", {}),
            "session_id": data.get("session_id")
        }
        
        await self.manager.send_message(websocket, {
            "type": "status",
            "status": "streaming"
        })
        
        async for state in self.orchestrator.stream(input_data):
            await self.manager.send_message(websocket, {
                "type": "stream",
                "data": {
                    "state": str(state),
                    "messages": [str(msg) for msg in state.get("messages", [])]
                }
            })
        
        await self.manager.send_message(websocket, {
            "type": "stream_end"
        })
    
    async def _handle_ping(self, websocket: WebSocket):
        """Handle ping message."""
        await self.manager.send_message(websocket, {
            "type": "pong"
        })
    
    async def _send_error(self, websocket: WebSocket, error: str):
        """Send error message."""
        await self.manager.send_message(websocket, {
            "type": "error",
            "error": error
        })
