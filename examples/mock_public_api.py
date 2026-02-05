import os
import re
from collections import Counter
from typing import Any, Dict, List, Optional

import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel, Field


app = FastAPI(title="Mock Public API", version="0.1.0")

TOKEN_PATTERN = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9_'-]+")

STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "have",
    "will",
    "your",
    "you",
    "are",
    "but",
    "not",
    "une",
    "des",
    "pour",
    "avec",
    "dans",
    "sur",
    "est",
    "sont",
    "les",
    "qui",
    "que",
    "pas",
}

TOPIC_KEYWORDS = {
    "finance": {"budget", "cost", "invoice", "payment", "expense", "finance", "facture"},
    "legal": {"contract", "policy", "compliance", "legal", "regulation", "terms", "juridique"},
    "project_management": {"timeline", "milestone", "planning", "deliverable", "project", "roadmap"},
    "operations": {"process", "workflow", "operation", "execution", "runbook", "incident"},
    "hr": {"hiring", "candidate", "onboarding", "employee", "talent", "recruitment"},
    "security": {"security", "risk", "breach", "access", "audit", "vulnerability"},
    "meetings": {"meeting", "agenda", "minutes", "followup", "action", "calendar"},
    "health": {"patient", "treatment", "clinical", "medical", "health", "diagnosis"},
    "email": {"email", "reply", "inbox", "message", "thread"},
    "documents": {"document", "summary", "analysis", "topic", "report", "dossier"},
}


class TopicsRequest(BaseModel):
    text: str
    topK: int = Field(default=8, ge=1, le=50)
    language: str = "auto"
    mode: str = "fast"
    documentId: Optional[str] = None
    context: Optional[Dict[str, Any]] = None


def _tokenize(text: str) -> List[str]:
    tokens = TOKEN_PATTERN.findall(text.lower())
    return [token for token in tokens if len(token) > 2 and token not in STOPWORDS]


def _topic_candidates(counter: Counter, top_k: int) -> List[Dict[str, float]]:
    label_scores: Dict[str, int] = {}

    for label, keywords in TOPIC_KEYWORDS.items():
        score = sum(counter.get(keyword, 0) for keyword in keywords)
        if score > 0:
            label_scores[label] = score

    if not label_scores:
        label_scores = dict(counter.most_common(top_k))

    sorted_topics = sorted(label_scores.items(), key=lambda item: item[1], reverse=True)[:top_k]
    if not sorted_topics:
        return []

    max_score = float(sorted_topics[0][1]) or 1.0
    return [
        {"label": label, "score": round(score / max_score, 4)}
        for label, score in sorted_topics
    ]


@app.post("/doc/topics")
def doc_topics(payload: TopicsRequest) -> Dict[str, Any]:
    tokens = _tokenize(payload.text)
    counter = Counter(tokens)
    topics = _topic_candidates(counter, payload.topK)
    return {
        "topics": topics,
        "documentId": payload.documentId,
        "mode": payload.mode,
    }


if __name__ == "__main__":
    host = os.getenv("MOCK_PUBLIC_API_HOST", "127.0.0.1")
    port = int(os.getenv("MOCK_PUBLIC_API_PORT", "3001"))
    uvicorn.run(app, host=host, port=port, log_level="info")
