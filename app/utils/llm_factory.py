import os
from typing import Dict, Any
from langchain_core.language_models import BaseChatModel
from langchain_aws import ChatBedrock
from app.utils.logger import get_logger
from app.utils.langfuse_integration import get_current_callbacks

logger = get_logger(__name__)

def get_llm(config: Dict[str, Any]) -> BaseChatModel:
    """Create an AWS Bedrock LLM instance from config."""
    model = config.get("model", "claude-3.5-sonnet")
    temperature = config.get("temperature", 0.7)
    region = config.get("region", os.getenv("AWS_REGION", "us-east-1"))

    # Map short names to full Bedrock model IDs
    model_id = model
    if not model_id.startswith("us.") and not model_id.startswith("global.") and not model_id.startswith("anthropic.") and not model_id.startswith("amazon.") and not model_id.startswith("meta."):
        model_mapping = {
            "claude-3-5-sonnet-v2": "us.anthropic.claude-3-5-sonnet-20241022-v2:0",
            "claude-3-5-sonnet-20241022-v2:0": "us.anthropic.claude-3-5-sonnet-20241022-v2:0",
            "claude-3-5-sonnet": "anthropic.claude-3-5-sonnet-20240620-v1:0",
            "claude-3.5-sonnet": "anthropic.claude-3-5-sonnet-20240620-v1:0",
            "claude-3-5-haiku": "anthropic.claude-3-5-haiku-20241022-v1:0",
            "claude-3-sonnet": "anthropic.claude-3-sonnet-20240229-v1:0",
            "claude-3-haiku": "anthropic.claude-3-haiku-20240307-v1:0",
            "claude-3-opus": "anthropic.claude-3-opus-20240229-v1:0",
            "claude-sonnet-4": "anthropic.claude-sonnet-4-20250514-v1:0",
            "claude-sonnet-4.5": "anthropic.claude-sonnet-4-5-20250929-v1:0",
            "titan": "amazon.titan-tg1-large",
            "titan-large": "amazon.titan-tg1-large",
            "nova-pro": "amazon.nova-pro-v1:0",
            "nova-lite": "amazon.nova-lite-v1:0",
            "nova-micro": "amazon.nova-micro-v1:0",
            "llama3-8b": "meta.llama3-8b-instruct-v1:0",
            "llama3-70b": "meta.llama3-70b-instruct-v1:0",
            "llama3.1-8b": "meta.llama3-1-8b-instruct-v1:0",
        }
        model_id = model_mapping.get(model, model)

    # Auto-inject Langfuse callbacks if a trace is active
    callbacks = get_current_callbacks() or None

    return ChatBedrock(
        model_id=model_id,
        region_name=region,
        model_kwargs={
            "temperature": temperature,
            "max_tokens": config.get("max_tokens", 4096)
        },
        callbacks=callbacks,
    )


def get_llm_with_fallback(config: Dict[str, Any]) -> BaseChatModel:
    """Get LLM with automatic fallback on quota/rate limit errors."""
    fallback_config = config.get("fallback")
    primary_llm = get_llm(config)

    if not fallback_config:
        return primary_llm

    fallback_llm = get_llm(fallback_config)
    return FallbackLLM(primary_llm, fallback_llm, config.get("provider", "unknown"))


class FallbackLLM(BaseChatModel):
    """LLM wrapper that falls back to secondary on quota/rate errors."""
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


__all__ = ["get_llm", "get_llm_with_fallback"]
