from typing import Dict, Any
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama
from app.utils.logger import get_logger

logger = get_logger(__name__)


def get_llm(config: Dict[str, Any]) -> BaseChatModel:
    """
    Factory function to create LLM instances.

    Supported providers: openai, anthropic, google, ollama.
    """
    provider = config.get("provider", "openai").lower()
    model = config.get("model", "gpt-4")
    temperature = config.get("temperature", 0.7)
    api_key = config.get("api_key")

    if provider == "openai":
        return ChatOpenAI(
            model=model,
            temperature=temperature,
            api_key=api_key
        )
    elif provider == "anthropic":
        return ChatAnthropic(
            model=model,
            temperature=temperature,
            api_key=api_key
        )
    elif provider == "google":
        return ChatGoogleGenerativeAI(
            model=model,
            temperature=temperature,
            google_api_key=api_key
        )
    elif provider == "ollama":
        base_url = config.get("base_url", "http://localhost:11434")
        return ChatOllama(
            model=model,
            temperature=temperature,
            base_url=base_url
        )
    else:
        return ChatOpenAI(
            model=model,
            temperature=temperature,
            api_key=api_key
        )


def get_llm_with_fallback(config: Dict[str, Any]) -> BaseChatModel:
    """
    Get LLM with automatic fallback support.

    If fallback config is provided, returns a FallbackLLM wrapper that
    automatically switches to fallback on quota/rate limit errors.
    """
    fallback_config = config.get("fallback")
    primary_llm = get_llm(config)

    if not fallback_config:
        return primary_llm

    fallback_llm = get_llm(fallback_config)
    return FallbackLLM(primary_llm, fallback_llm, config.get("provider", "unknown"))


class FallbackLLM(BaseChatModel):
    """LLM wrapper that falls back to secondary LLM on quota/rate errors."""
    primary: BaseChatModel
    fallback: BaseChatModel
    primary_name: str

    def __init__(self, primary: BaseChatModel, fallback: BaseChatModel, primary_name: str):
        super().__init__(primary=primary, fallback=fallback, primary_name=primary_name)

    @property
    def _llm_type(self) -> str:
        return "fallback_llm"

    def _is_quota_error(self, error: Exception) -> bool:
        error_str = str(error).lower()
        quota_indicators = [
            "quota", "rate limit", "rate_limit", "ratelimit",
            "too many requests", "429", "resource exhausted", "resourceexhausted",
        ]
        return any(indicator in error_str for indicator in quota_indicators)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        try:
            return self.primary._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
        except Exception as e:
            if self._is_quota_error(e):
                logger.warning(f"[FALLBACK] {self.primary_name} quota exceeded, switching to fallback: {e}")
                return self.fallback._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
            raise

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        try:
            return await self.primary._agenerate(messages, stop=stop, run_manager=run_manager, **kwargs)
        except Exception as e:
            if self._is_quota_error(e):
                logger.warning(f"[FALLBACK] {self.primary_name} quota exceeded, switching to fallback: {e}")
                return await self.fallback._agenerate(messages, stop=stop, run_manager=run_manager, **kwargs)
            raise
