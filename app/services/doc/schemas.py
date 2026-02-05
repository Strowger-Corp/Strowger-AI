from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class DetectTopicsRequest(BaseModel):
    text: str
    topK: int = Field(default=8, ge=1, le=50)
    language: Literal["auto", "fr", "en"] = "auto"
    mode: str = "fast"
    documentId: Optional[str] = None
    context: Optional[Dict[str, Any]] = None

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("text must not be empty")
        return value
