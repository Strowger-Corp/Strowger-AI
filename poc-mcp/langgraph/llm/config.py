"""
Configuration des LLMs pour LangGraph
"""
import os
from typing import Literal
from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Charger les variables d'environnement
load_dotenv()

LLMProvider = Literal["openai", "gemini", "huggingface"]


class LLMConfig(BaseModel):
    """Configuration des LLMs"""
    
    provider: LLMProvider = Field(default="huggingface")
    openai_api_key: str | None = Field(default=None)
    gemini_api_key: str | None = Field(default=None)
    huggingface_api_key: str | None = Field(default=None)
    mcp_server_url: str = Field(default="http://localhost:3000")
    calendar_timezone: str = Field(default="Africa/Tunis")
    
    # Modèles par défaut
    openai_model: str = Field(default="gpt-4o")
    gemini_model: str = Field(default="gemini-2.5-flash")  # Updated from gemini-pro
    #huggingface_model: str = Field(default="mistralai/Mistral-7B-Instruct-v0.2")
    
    class Config:
        env_prefix = ""


def get_llm_config() -> LLMConfig:
    """Charge la configuration depuis les variables d'environnement"""
    return LLMConfig(
        provider=os.getenv("LLM_PROVIDER", "huggingface"),
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        gemini_api_key=os.getenv("GEMINI_API_KEY"),
        huggingface_api_key=os.getenv("HUGGINGFACE_API_KEY"),
        mcp_server_url=os.getenv("MCP_SERVER_URL", "http://localhost:3000"),
        calendar_timezone=os.getenv("CALENDAR_TIMEZONE", "Africa/Tunis"),
    )


def validate_config(config: LLMConfig) -> None:
    """Valide que les clés API nécessaires sont présentes"""
    if config.provider == "openai" and not config.openai_api_key:
        raise ValueError("OPENAI_API_KEY est requis pour le provider 'openai'")
    if config.provider == "gemini" and not config.gemini_api_key:
        raise ValueError("GEMINI_API_KEY est requis pour le provider 'gemini'")
    if config.provider == "huggingface" and not config.huggingface_api_key:
        raise ValueError("HUGGINGFACE_API_KEY est requis pour le provider 'huggingface'")
