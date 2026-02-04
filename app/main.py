from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.routes import router
from app.api.websocket import websocket_router
from app.api.documents import router as documents_router
from config import load_config
from app.utils.logger import get_logger

logger = get_logger(__name__)

def create_app() -> FastAPI:
    config = load_config()
    
    app = FastAPI(
        title="Strowger AI",
        description="LangGraph Orchestrator with MCP support",
        version="1.0.0"
    )
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.get("websocket", {}).get("allowed_origins", ["*"]),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    app.include_router(router)
    app.include_router(websocket_router)
    app.include_router(documents_router)
    
    @app.get("/")
    async def root():
        return {"message": "Strowger AI Orchestrator API", "version": "1.0.0"}
    
    return app

app = create_app()
