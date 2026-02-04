from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, Dict, Any
from app.core.orchestrator import Orchestrator
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1", tags=["orchestrator"])

# TODO: Add your request/response models
class ProcessRequest(BaseModel):
    message: str
    context: Optional[Dict[str, Any]] = {}
    session_id: Optional[str] = None

class ProcessResponse(BaseModel):
    response: str
    session_id: Optional[str] = None
    error: Optional[str] = None

class HealthResponse(BaseModel):
    status: str
    version: str = "1.0.0"

def get_orchestrator() -> Orchestrator:
    from app.core.orchestrator import get_orchestrator_instance
    return get_orchestrator_instance()

@router.post("/process", response_model=ProcessResponse)
async def process_message(
    request: ProcessRequest,
    orchestrator: Orchestrator = Depends(get_orchestrator)
):
    """
    Process a message through the orchestrator.
    
    TODO: Add validation, rate limiting, authentication
    """
    try:
        input_data = {
            "message": request.message,
            "context": request.context,
            "session_id": request.session_id
        }
        
        result = await orchestrator.process(input_data)
        
        return ProcessResponse(
            response=result.get("response", ""),
            session_id=request.session_id,
            error=result.get("error")
        )
    except Exception as e:
        logger.error(f"API error processing message: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/health", response_model=HealthResponse)
async def health_check():
    """
    Health check endpoint.
    
    TODO: Add health checks (database, services, etc.)
    """
    return HealthResponse(status="healthy")

@router.get("/tools")
async def list_tools(orchestrator: Orchestrator = Depends(get_orchestrator)):
    """
    List available MCP tools.
    
    TODO: Add filtering, pagination, search
    """
    try:
        tools = await orchestrator.mcp_client.list_tools()
        return {"tools": tools}
    except Exception as e:
        logger.error(f"Error listing tools: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# TODO: Add more endpoints as needed
# @router.post("/custom-endpoint")
# async def custom_endpoint():
#     pass
