from fastapi import APIRouter, Depends, HTTPException
import httpx

from app.services.doc.schemas import DetectTopicsRequest
from app.services.doc.topics import detect_important_topics
from app.services.public_api.client import PublicApiClient
from config import load_config

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


def get_public_api_client() -> PublicApiClient:
    config = load_config()
    public_api = config.get("public_api", {})
    return PublicApiClient(
        base_url=public_api.get("base_url", "http://localhost:3001"),
        api_key=public_api.get("api_key"),
        timeout_s=float(public_api.get("timeout_s", 8)),
    )


@router.post("/topics")
async def document_topics(
    request: DetectTopicsRequest,
    public_api_client: PublicApiClient = Depends(get_public_api_client),
):
    try:
        return await detect_important_topics(request, public_api_client)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except httpx.HTTPStatusError as e:
        detail = e.response.text if e.response is not None else str(e)
        status_code = e.response.status_code if e.response is not None else 502
        raise HTTPException(status_code=status_code, detail=detail) from e
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Public API request failed: {str(e)}") from e
