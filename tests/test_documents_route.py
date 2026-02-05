import asyncio
import json

import httpx

from app.api.documents import document_topics
from app.services.doc.schemas import DetectTopicsRequest
from app.services.public_api.client import PublicApiClient


def test_documents_topics_route_proxies_payload():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            status_code=200,
            json={"topics": [{"label": "compliance", "score": 0.97}]},
        )

    mock_client = PublicApiClient(
        base_url="http://public-api.local",
        timeout_s=2,
        transport=httpx.MockTransport(handler),
    )

    async def run_request():
        request = DetectTopicsRequest(
            text="Analyse de ce document",
            topK=4,
            language="en",
            mode="fast",
            documentId="doc-42",
        )
        return await document_topics(request, public_api_client=mock_client)

    response = asyncio.run(run_request())

    assert response == {"topics": [{"label": "compliance", "score": 0.97}]}
    assert captured == {
        "path": "/doc/topics",
        "payload": {
            "text": "Analyse de ce document",
            "topK": 4,
            "language": "en",
            "mode": "fast",
            "documentId": "doc-42",
        },
    }
