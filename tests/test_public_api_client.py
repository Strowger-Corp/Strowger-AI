import asyncio
import json

import httpx
import pytest

from app.integrations.public_api_client import PublicApiClient


def test_detect_topics_success():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        captured["auth"] = request.headers.get("authorization")
        return httpx.Response(
            status_code=200,
            json={"topics": [{"label": "finance", "score": 0.91}]},
        )

    transport = httpx.MockTransport(handler)
    client = PublicApiClient(
        base_url="http://public-api.local",
        api_key="secret-token",
        timeout_s=2,
        transport=transport,
    )

    result = asyncio.run(
        client.detect_topics(
            text="Document important",
            topK=5,
            language="fr",
            mode="fast",
            documentId="doc-123",
        )
    )

    assert result["topics"][0]["label"] == "finance"
    assert captured["path"] == "/doc/topics"
    assert captured["auth"] == "Bearer secret-token"
    assert captured["payload"] == {
        "text": "Document important",
        "topK": 5,
        "language": "fr",
        "mode": "fast",
        "documentId": "doc-123",
    }


def test_detect_topics_failure_raises_http_status_error():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=500, json={"error": "boom"})

    transport = httpx.MockTransport(handler)
    client = PublicApiClient(
        base_url="http://public-api.local",
        timeout_s=2,
        transport=transport,
    )

    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(client.detect_topics(text="x"))
