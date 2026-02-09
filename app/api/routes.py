from typing import List, Dict, Any, Optional
from pydantic import BaseModel

from app.core.orchestrator import run_workflow
from app.utils.logger import logger

# --- Pydantic Models (Exported for app.py) ---

class HealthResponse(BaseModel):
    status: str
    version: str = "1.0.0"

class RecommendationRequest(BaseModel):
    query: str
    top_k: int = 5
    user_id: Optional[str] = "anonymous"
    use_embeddings: bool = True
    use_reasoning: bool = False

class RecommendationResponse(BaseModel):
    query: str
    recommendations: List[Dict[str, Any]]
    count: int

# --- Logic Functions (Exported for app.py) ---

def health() -> HealthResponse:
    """Health check logic."""
    return HealthResponse(status="healthy")

def recommend(request: RecommendationRequest) -> RecommendationResponse:
    """
    Recommendation logic using the run_workflow orchestrator.
    """
    try:
        logger.info(f"Processing recommendation for user {request.user_id}: {request.query}")

        # Call the orchestrator
        results = run_workflow(
            context=request.query,
            top_k=request.top_k,
            mode="mock",       # You might want to make this dynamic based on environment
            user_id=request.user_id,
            enable_reasoning=request.use_reasoning,
            enable_embeddings=request.use_embeddings
        )

        return RecommendationResponse(
            query=request.query,
            recommendations=results,
            count=len(results)
        )
    except Exception as e:
        logger.error(f"Error in recommend logic: {e}")
        # Re-raise the exception so app.py can catch it and return a 500
        raise e