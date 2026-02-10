"""FastAPI application for Strowger AI."""

import os
from dotenv import load_dotenv
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from app.utils.config import get_config
from app.core.orchestrator import get_orchestrator_instance
from pydantic import BaseModel
from typing import Optional, Dict, Any
load_dotenv()
from app.api.routes import (
    health,
    recommend,
    RecommendationRequest,
    RecommendationResponse,
    HealthResponse,
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown."""
    # Startup
    config = get_config()
    print(f"\n🚀 Strowger AI Server Starting")
    print(f"   Mode: {config['mode']}")
    print(f"   LLM: {config['llm_mode']}")
    print(f"   Embeddings: {config['embedding_mode']}")
    print(f"   Vector Store: {config['vector_store']}")
    print(f"   URL: http://localhost:8000")
    print(f"   Docs: http://localhost:8000/docs\n")
    
    yield
    
    # Shutdown
    print("\n✓ Strowger AI Server Stopped\n")


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    
    app = FastAPI(
        title="Strowger AI",
        description="Personal Assistant Recommendation Engine with RAG + LangGraph",
        version="0.0.1",
        lifespan=lifespan,
    )
    
    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Health check endpoint
    @app.get("/health", response_model=HealthResponse, tags=["System"])
    async def health_check():
        """Check API health and configuration."""
        try:
            return health()
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Health check failed: {str(e)}")
    
    # Recommendations endpoint
    @app.post("/recommend", response_model=RecommendationResponse, tags=["Recommendations"])
    async def get_recommendations(request: RecommendationRequest):
        """Get personalized recommendations.

        Query parameters:
        - query: User intent or question
        - top_k: Number of recommendations (default: 5)
        - user_id: User identifier (default: anonymous)
        - use_embeddings: Use semantic search (default: true)
        - use_feedback: Include feedback weights (default: true)
        - use_reasoning: Add LLM explanations (default: false)
        - retrieval_method: "dense", "sparse", or "hybrid" (default: hybrid)

        Example:
        ```json
        {
            "query": "I want a good Python tutorial",
            "top_k": 5,
            "user_id": "user123",
            "use_embeddings": true,
            "use_reasoning": false
        }
        ```
        """
        try:
            return recommend(request)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Recommendation failed: {str(e)}")

    # LangGraph Orchestrator endpoint (web search + calendar)
    class ProcessRequest(BaseModel):
        message: str
        session_id: Optional[str] = None
        context: Optional[Dict[str, Any]] = None

    class ProcessResponse(BaseModel):
        response: str
        state: Optional[Dict[str, Any]] = None
        error: Optional[str] = None

    @app.post("/webcalendar", response_model=ProcessResponse, tags=["LangGraph"])
    async def process_message(request: ProcessRequest):
        """Process message through LangGraph workflow (web search + calendar).

        This endpoint uses the LangGraph orchestrator to:
        - Route queries to web search or calendar tools
        - Extract and score web content
        - Manage calendar events
        - Generate AI-powered responses using AWS Bedrock

        Example:
        ```json
        {
            "message": "recherche prix bitcoin 2026",
            "session_id": "user123",
            "context": {}
        }
        ```
        """
        try:
            orchestrator = get_orchestrator_instance()
            input_data = {
                "message": request.message,
                "session_id": request.session_id or "default",
                "context": request.context or {}
            }
            result = await orchestrator.process(input_data)

            # Clean state to remove non-serializable objects
            state = result.get("state", {})
            if state:
                # Remove non-serializable objects
                state = {k: v for k, v in state.items()
                        if k not in ["mcp_client", "config", "messages"]}

            return ProcessResponse(
                response=result.get("response", ""),
                state=state if state else None,
                error=result.get("error")
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")
    
    # Root endpoint
    @app.get("/", tags=["System"])
    async def root():
        """Root endpoint - redirects to /docs."""
        return {
            "message": "Welcome to Strowger AI",
            "docs": "/docs",
            "health": "/health",
            "recommend": "/recommend",
            "webcalendar": "/webcalendar"
        }
    
    return app


# Create app instance
app = create_app()


if __name__ == "__main__":
    import uvicorn
    
    config = get_config()
    port = int(os.getenv("PORT", "8000"))
    host = os.getenv("HOST", "0.0.0.0")
    reload = config['mode'] == "mock"  # Only reload in dev mode
    
    uvicorn.run(
        "app.api.app:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info",
    )
