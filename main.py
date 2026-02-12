import uvicorn
from config import load_config  # IMPORTANT: load .env BEFORE any app imports
from app.api.app import app
from app.utils.logger import get_logger

logger = get_logger(__name__)

if __name__ == "__main__":
    config = load_config()
    ws_config = config.get("websocket", {})
    
    logger.info("Starting Strowger AI Orchestrator...")
    logger.info(f"Server: {ws_config.get('host', '0.0.0.0')}:{ws_config.get('port', 8000)}")
    
    uvicorn.run(
        app,
        host=ws_config.get("host", "0.0.0.0"),
        port=ws_config.get("port", 8000),
        log_level=config.get("logging", {}).get("level", "info").lower()
    )
