from typing import Any, Dict

from app.domain.doc.schemas import DetectTopicsRequest
from app.integrations.public_api_client import PublicApiClient


async def detect_important_topics(
    request: DetectTopicsRequest,
    public_api_client: PublicApiClient,
) -> Dict[str, Any]:
    text = request.text.strip()
    if not text:
        raise ValueError("text must not be empty")

    return await public_api_client.detect_topics(
        text=text,
        topK=request.topK,
        language=request.language,
        mode=request.mode,
        documentId=request.documentId,
    )
