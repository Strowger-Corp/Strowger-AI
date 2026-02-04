import json

import httpx
from fastapi.testclient import TestClient

from app.api.documents import get_public_api_client
from app.integrations.public_api_client import PublicApiClient
from app.main import app


def test_documents_topics_route_proxies_payload():
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        assert request.url.path == "/doc/topics"
        assert payload == {
            "text": "Analyse de ce document",
            "topK": 4,
            "language": "en",
            "mode": "fast",
            "documentId": "doc-42",
        }
        return httpx.Response(
            status_code=200,
            json={"topics": [{"label": "compliance", "score": 0.97}]},
        )

    mock_client = PublicApiClient(
        base_url="http://public-api.local",
        timeout_s=2,
        transport=httpx.MockTransport(handler),
    )

    app.dependency_overrides[get_public_api_client] = lambda: mock_client
    try:
        client = TestClient(app)
        response = client.post(
            "/api/v1/documents/topics",
            json={
                "text": "Analyse de ce document",
                "topK": 4,
                "language": "en",
                "mode": "fast",
                "documentId": "doc-42",
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"topics": [{"label": "compliance", "score": 0.97}]}
