import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.routes import router
from app.api.websocket import websocket_router
from config import load_config
from app.utils.logger import get_logger
from app.utils.observability import RequestLogger
from app.utils.langfuse_integration import shutdown as langfuse_shutdown
from app.core.orchestrator import run_workflow

# Load environment variables from .env file
load_dotenv()

logger = get_logger(__name__)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    config = load_config()
    app = FastAPI(
        title="Strowger AI Orchestrator API",
        description="Personal History Recommendation Engine with Notes Integration",
        version="1.0.0"
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.get("websocket", {}).get("allowed_origins", ["*"]),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestLogger)

    # Include routers - they handle all /health, /notes, /recommend endpoints
    app.include_router(router)
    app.include_router(websocket_router)

    @app.get("/")
    async def root():
        return {"message": "Strowger AI Orchestrator API", "version": "1.0.0"}

    @app.on_event("shutdown")
    async def shutdown_event():
        langfuse_shutdown()

    return app


def main():
    """Small CLI entry for manual runs during development.

    Reads simple env vars and runs the workflow using mock data by default.
    """
    intent = os.getenv("STROWGER_INTENT", "I want to stay healthy and fit tomorrow")
    top_k = int(os.getenv("STROWGER_TOP_K", "4"))

    results = run_workflow(
        context=intent,
        top_k=top_k,
        mode=os.getenv("STROWGER_MODE", "mock"),
        enable_embeddings=(os.getenv("STROWGER_EMBEDDING_MODE", "mock") != "mock"),
        enable_reasoning=(os.getenv("STROWGER_LLM_MODE", "mock") != "mock"),
    )

    for i, rec in enumerate(results, 1):
        print(f"{i}. {rec['text']} (score: {rec['_score']:.2%})")


# Create the app instance
app = create_app()


if __name__ == "__main__":
    main()
