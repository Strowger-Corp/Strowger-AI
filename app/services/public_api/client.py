from typing import Any, Dict, Optional

import httpx


class PublicApiClient:
    """Client for the external public API (NestJS)."""

    def __init__(
        self,
        base_url: str,
        api_key: Optional[str] = None,
        timeout_s: float = 8.0,
        transport: Optional[httpx.BaseTransport] = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = httpx.Timeout(timeout_s)
        self.transport = transport

    async def detect_topics(
        self,
        text: str,
        topK: int = 8,
        language: str = "auto",
        mode: str = "fast",
        documentId: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "text": text,
            "topK": topK,
            "language": language,
            "mode": mode,
        }
        if documentId:
            payload["documentId"] = documentId

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        async with httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self.timeout,
            transport=self.transport,
        ) as client:
            response = await client.post("/doc/topics", json=payload, headers=headers)
            response.raise_for_status()
            return response.json()
