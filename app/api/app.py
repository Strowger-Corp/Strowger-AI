"""FastAPI application for Strowger AI."""

import os
from dotenv import load_dotenv
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

# Load environment variables from .env file
load_dotenv()
from app.api.routes import (
    health,
    recommend,
    RecommendationRequest,
    RecommendationResponse,
    HealthResponse,
)
from app.utils.config import get_config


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
    
    # Root endpoint
    @app.get("/", tags=["System"])
    async def root():
        """Root endpoint - redirects to /docs."""
        return {
            "message": "Welcome to Strowger AI",
            "docs": "/docs",
            "health": "/health",
            "recommend": "/recommend"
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
