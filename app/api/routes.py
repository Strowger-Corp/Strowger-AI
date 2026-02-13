"""FastAPI routes for Strowger AI recommendation engine."""

from typing import Dict, List, Optional
from fastapi import APIRouter
from pydantic import BaseModel
from app.core.orchestrator import run_workflow, get_orchestrator_instance, LANGGRAPH_AVAILABLE
from app.utils.config import get_config

# Import the notes graph workflow
from app.core.notes_graph import notes_app

# Import calendar handlers
from app.services.mcp.google_calendar import (
    calendar_list_events,
    calendar_create_event,
    calendar_delete_event,
    calendar_update_event,
    calendar_search_events,
    calendar_prioritize_handler,
    calendar_reminder_handler, 
)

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


# --- Calendar models ---

class CalendarListRequest(BaseModel):
    """Request to list calendar events."""
    time_min: Optional[str] = None
    time_max: Optional[str] = None
    max_results: int = 10


class CalendarCreateRequest(BaseModel):
    """Request to create a calendar event."""
    summary: str
    start_time: str
    end_time: Optional[str] = None
    description: str = ""
    location: str = ""


class CalendarDeleteRequest(BaseModel):
    """Request to delete a calendar event."""
    event_id: Optional[str] = None
    summary: Optional[str] = None
    time_min: Optional[str] = None
    start_time: Optional[str] = None


class CalendarUpdateRequest(BaseModel):
    """Request to update a calendar event."""
    summary: str
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    description: Optional[str] = None
    location: Optional[str] = None


class CalendarSearchRequest(BaseModel):
    """Request to search calendar events."""
    query: str
    max_results: int = 10


class ProcessDocDeadlinesRequest(BaseModel):
    """Request to extract deadlines from a document."""
    text: str
    mode: str = "fast"
    language: str = "auto"
    urgency_threshold: str = "low"
    session_id: Optional[str] = None


class ProcessRequest(BaseModel):
    """Natural language request routed through the MCP orchestrator."""
    message: str
    session_id: Optional[str] = None
    context: Optional[Dict] = {}


class CalendarPrioritizeRequest(BaseModel):
    """Request to prioritize calendar events."""
    time_min: Optional[str] = None
    time_max: Optional[str] = None
    max_results: int = 10


class CalendarReminderRequest(BaseModel):
    """Request to check meeting reminders."""
    hours_ahead: int = 24
    max_results: int = 10


class EmailReplyRequest(BaseModel):
    """Request to generate email reply suggestions."""
    subject: str
    body: str
    sender: str
    recipients: List[str]
    user_id: Optional[str] = None
    email_id: Optional[str] = None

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

@router.post("/calendar/events/prioritize")
async def prioritize_calendar_events(request: CalendarPrioritizeRequest) -> Dict:
    """Prioritize calendar events by importance score."""
    result = await calendar_prioritize_handler(
        time_min=request.time_min,
        time_max=request.time_max,
        max_results=request.max_results,
    )
    return {"status": "success", "result": result}


@router.post("/calendar/events/reminder")
async def check_meeting_reminders(request: CalendarReminderRequest) -> Dict:
    """Check upcoming meetings and get intelligent reminders."""
    result = await calendar_reminder_handler(
        hours_ahead=request.hours_ahead,
        max_results=request.max_results,
    )
    return {"status": "success", "result": result}
# ============================================================================
# PROCESS ENDPOINT (natural language → orchestrator with MCP tools)
# ============================================================================

@router.post("/process")
async def process_message(request: ProcessRequest) -> Dict:
    """Process a natural language message through the MCP orchestrator.

    Routes the message through LangGraph which decides whether to use
    MCP tools (Google Calendar, web search, etc.) or respond directly.

    Example:
        {"message": "montre mon agenda de cette semaine"}
        {"message": "ajoute une réunion lundi prochain à 14h intitulé Daily"}
    """
    orchestrator = get_orchestrator_instance()
    result = await orchestrator.process({
        "message": request.message,
        "session_id": request.session_id,
        "context": request.context or {},
    })
    return {
        "status": "error" if result.get("error") else "success",
        "response": result.get("response", ""),
    }


# ============================================================================
# DOCUMENT DEADLINES ENDPOINT
# ============================================================================

@router.post("/process/doc-deadlines")
async def process_doc_deadlines(request: ProcessDocDeadlinesRequest) -> Dict:
    """Extract deadlines and due dates from a document.

    Example:
        {"text": "Le rapport doit etre remis avant le 15 mars. La revue de code est pour vendredi."}
    """
    orchestrator = get_orchestrator_instance()
    result = await orchestrator.process({
        "message": "extract deadlines",
        "session_id": request.session_id,
        "context": {
            "task": "doc_deadlines",
            "text": request.text,
            "mode": request.mode,
            "language": request.language,
            "urgency_threshold": request.urgency_threshold,
        },
    })
    return {
        "status": "error" if result.get("error") else "success",
        "response": result.get("response", ""),
    }


# ============================================================================
# CALENDAR ENDPOINTS
# ============================================================================

@router.post("/calendar/events")
async def list_calendar_events(request: CalendarListRequest) -> Dict:
    """List upcoming calendar events."""
    result = await calendar_list_events(
        time_min=request.time_min,
        time_max=request.time_max,
        max_results=request.max_results,
    )
    return {"status": "success", "result": result}


@router.post("/calendar/events/create")
async def create_calendar_event(request: CalendarCreateRequest) -> Dict:
    """Create a new calendar event."""
    result = await calendar_create_event(
        summary=request.summary,
        start_time=request.start_time,
        end_time=request.end_time,
        description=request.description,
        location=request.location,
    )
    return {"status": "success", "result": result}


@router.post("/calendar/events/delete")
async def delete_calendar_event(request: CalendarDeleteRequest) -> Dict:
    """Delete a calendar event by ID or summary."""
    result = await calendar_delete_event(
        event_id=request.event_id,
        summary=request.summary,
        time_min=request.time_min,
        start_time=request.start_time,
    )
    return {"status": "success", "result": result}


@router.post("/calendar/events/update")
async def update_calendar_event(request: CalendarUpdateRequest) -> Dict:
    """Update an existing calendar event."""
    result = await calendar_update_event(
        summary=request.summary,
        start_time=request.start_time,
        end_time=request.end_time,
        description=request.description,
        location=request.location,
    )
    return {"status": "success", "result": result}


@router.post("/calendar/events/search")
async def search_calendar_events(request: CalendarSearchRequest) -> Dict:
    """Search calendar events by keyword."""
    result = await calendar_search_events(
        query=request.query,
        max_results=request.max_results,
    )
    return {"status": "success", "result": result}


@router.post("/email/reply-suggestions")
async def get_email_reply_suggestions(request: EmailReplyRequest) -> Dict:
    """
    Generate email reply suggestions with different tones.

    Request body:
    {
        "subject": "Original email subject",
        "body": "Original email body",
        "sender": "sender@example.com",
        "recipients": ["recipient@example.com"],
        "user_id": "optional_user_id",
        "email_id": "optional_email_id"
    }

    Returns:
    {
        "replies": [
            {"tone": "formal", "subject": "Re: ...", "body": "...", "reasoning": "..."},
            {"tone": "friendly", "subject": "Re: ...", "body": "...", "reasoning": "..."},
            {"tone": "brief", "subject": "Re: ...", "body": "...", "reasoning": "..."}
        ],
        "email_id": "...",
        "classification": "high|medium|low"
    }
    """
    from app.utils.config import load_config
    
    orchestrator = get_orchestrator_instance()
    state = {
        "messages": [],
        "context": {
            "subject": request.subject,
            "body": request.body,
            "sender": request.sender,
            "recipients": request.recipients,
            "user_id": request.user_id,
            "email_id": request.email_id,
            "task": "email_reply",
        },
        "email_reply_request": {},
        "config": load_config(),
    }

    result = await orchestrator.graph.ainvoke(state)

    if result.get("error"):
        return {"error": result["error"]}

    return result.get("email_reply_result", {})


__all__ = [
    "router",  # Main export
    "health",
    "recommend",
    "create_note",
    "list_calendar_events",
    "create_calendar_event",
    "delete_calendar_event",
    "update_calendar_event",
    "search_calendar_events",
    "get_email_reply_suggestions",
    "RecommendationRequest",
    "CreateNoteRequest",
    "RecommendationResponse",
    "HealthResponse",
    "CalendarListRequest",
    "CalendarCreateRequest",
    "CalendarDeleteRequest",
    "CalendarUpdateRequest",
    "CalendarSearchRequest",
    "EmailReplyRequest",
    "ProcessRequest",
    "process_message",
]
