"""FastAPI routes for Strowger AI recommendation engine."""

from typing import Dict, List, Optional
from fastapi import APIRouter
from pydantic import BaseModel
from app.core.orchestrator import run_workflow, LANGGRAPH_AVAILABLE
from app.utils.config import get_config

# Import the notes graph workflow
from app.core.notes_graph import notes_app

# Create API router
router = APIRouter()


class RecommendationRequest(BaseModel):
    """Request for recommendations."""
    query: str
    top_k: int = 5
    user_id: Optional[str] = None
    use_embeddings: bool = True
    use_feedback: bool = True
    use_reasoning: bool = False
    retrieval_method: str = "hybrid"


class CreateNoteRequest(BaseModel):
    """Request to create a new note and extract preferences."""
    user_id: str
    content: str
    metadata: Optional[Dict] = {}


class RecommendationItem(BaseModel):
    """Single recommendation item."""
    id: str
    text: str
    score: float
    reasoning: Optional[str] = None
    metadata: Optional[Dict] = None


class RecommendationResponse(BaseModel):
    """Response with recommendations."""
    query: str
    results: List[RecommendationItem]
    metadata: Dict
    mode: str


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    mode: str
    langgraph_available: bool
    config: Dict


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Health check endpoint."""
    config = get_config()
    return HealthResponse(
        status="ok",
        mode=config['mode'],
        langgraph_available=LANGGRAPH_AVAILABLE,
        config={
            "mode": config['mode'],
            "llm_mode": config['llm_mode'],
            "embedding_mode": config['embedding_mode'],
            "vector_store": config['vector_store'],
        }
    )


@router.post("/notes")
def create_note(request: CreateNoteRequest) -> Dict:
    """Create a new note and trigger preference extraction.

    This endpoint:
    1. Saves the note content to the database.
    2. Runs an LLM extraction to find preferences in the note.
    3. Updates the user's preferences if found.
    """
    try:
        # Prepare state for the notes graph
        initial_state = {
            "user_id": request.user_id,
            "content": request.content,
            "extracted_preferences": []
        }
        
        # Run the Notes Graph workflow
        result_state = notes_app.invoke(initial_state)
        
        return {
            "status": "success",
            "message": "Note processed successfully",
            "extracted_preferences": result_state.get("extracted_preferences", []),
            "user_id": request.user_id
        }
    except Exception as e:
        return {
            "status": "error",
            "message": str(e)
        }


@router.post("/recommend", response_model=RecommendationResponse)
def recommend(request: RecommendationRequest) -> RecommendationResponse:
    """Get recommendations for a query.

    Args:
        request: Recommendation request with query and options

    Returns:
        Recommendations with scores and optional reasoning
    """
    config = get_config()
    
    # Use legacy orchestrator or new LangGraph version
    if LANGGRAPH_AVAILABLE and request.use_reasoning:
        # Use advanced LangGraph orchestration
        from app.core.orchestrator import LangGraphOrchestrator
        from app.core.rag import RAGRetriever, RAGRanker, RAGAugmenter
        from app.utils.config import create_vector_store, create_llm_reasoner
        
        vector_store = create_vector_store()
        llm_reasoner = create_llm_reasoner()
        
        retriever = RAGRetriever(vector_store, vector_store.embedder)
        ranker = RAGRanker
        augmenter = RAGAugmenter(llm_reasoner)
        
        orchestrator = LangGraphOrchestrator(
            rag_retriever=retriever,
            rag_ranker=ranker,
            rag_augmenter=augmenter,
            llm_reasoner=llm_reasoner,
        )
        
        result = orchestrator.run(
            request.query,
            user_id=request.user_id or "api_user",
            top_k=request.top_k,
            use_embeddings=request.use_embeddings,
            use_feedback=request.use_feedback,
            use_reasoning=True,
            retrieval_method=request.retrieval_method,
        )
        
        items = []
        for item in result["results"]:
            if isinstance(item, dict):
                items.append(RecommendationItem(
                    id=item.get("id", "unknown"),
                    text=item.get("text", ""),
                    score=item.get("score", 0.0),
                    reasoning=item.get("reasoning"),
                    metadata=item.get("metadata"),
                ))
            else:
                items.append(RecommendationItem(
                    id="unknown",
                    text=str(item),
                    score=0.0,
                ))
        
        return RecommendationResponse(
            query=request.query,
            results=items,
            metadata=result.get("metadata", {}),
            mode=config.mode,
        )
    else:
        # Use legacy orchestrator (Now includes Notes integration!)
        results = run_workflow(
            context=request.query,
            top_k=request.top_k,
            mode=config['mode'],
            user_id=request.user_id,
            enable_embeddings=request.use_embeddings,
            enable_reasoning=request.use_reasoning,
            embedding_mode=config['embedding_mode'],
            llm_mode=config['llm_mode'],
        )
        
        items = [
            RecommendationItem(
                id=rec.get("id", f"item_{i}"),
                text=rec.get("text", ""),
                score=rec.get("_score", 0.0),
                reasoning=rec.get("reasoning"),
                metadata={k: v for k, v in rec.items() 
                         if k not in ["id", "text", "_score", "reasoning"]},
            )
            for i, rec in enumerate(results)
        ]
        
        return RecommendationResponse(
            query=request.query,
            results=items,
            metadata={
                "count": len(items),
                "mode": config['mode'],
            },
            mode=config['mode'],
        )


__all__ = [
    "router",  # Main export
    "health",
    "recommend",
    "create_note",
    "RecommendationRequest",
    "CreateNoteRequest",
    "RecommendationResponse",
    "HealthResponse"
]
