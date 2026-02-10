from typing import Dict, Any
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_aws import ChatBedrock

def get_llm(config: Dict[str, Any]) -> BaseChatModel:
    """
    Factory function to create LLM instances.

    Supported providers:
    - bedrock
    - openai
    - anthropic
    - google
    """
    provider = config.get("provider", "openai").lower()
    model = config.get("model", "claude-3.5-sonnet")
    temperature = float(config.get("temperature", 0.7))
    api_key = config.get("api_key")

    if provider == "bedrock":
        import os
        region = config.get("region", os.getenv("AWS_REGION", "us-east-1"))
        max_tokens = int(config.get("max_tokens", 4096))

        # Allow common names -> inference profile IDs when needed
        model_id = model
        if not model_id.startswith("us.") and not model_id.startswith("global."):
            model_mapping = {
                "claude-3.5-sonnet": "us.anthropic.claude-3-5-sonnet-20241022-v2:0",
                "claude-3.5-haiku": "us.anthropic.claude-3-5-haiku-20241022-v1:0",
                "claude-3-sonnet": "us.anthropic.claude-3-sonnet-20240229-v1:0",
                "claude-3-haiku": "us.anthropic.claude-3-haiku-20240307-v1:0",
            }
            model_id = model_mapping.get(model, model)

        return ChatBedrock(
            model_id=model_id,
            region_name=region,
            model_kwargs={"temperature": temperature, "max_tokens": max_tokens},
        )

    if provider == "openai":
        return ChatOpenAI(model=model, temperature=temperature, api_key=api_key)

    if provider == "anthropic":
        return ChatAnthropic(model=model, temperature=temperature, api_key=api_key)

    if provider == "google":
        return ChatGoogleGenerativeAI(model=model, temperature=temperature, google_api_key=api_key)

    # Default fallback
    return ChatOpenAI(model=model, temperature=temperature, api_key=api_key)


def get_llm_with_fallback(config: Dict[str, Any]) -> BaseChatModel:
    """
    API expected by decision.py/response.py.
    Since the team uses Bedrock, we keep behavior simple and explicit.
    """
    try:
        return get_llm(config or {})
    except Exception as e:
        provider = (config or {}).get("provider", "bedrock")
        raise RuntimeError(
            f"Failed to initialize LLM provider '{provider}'. "
            f"Check AWS creds/region/model_id and installed deps. Original error: {e}"
        )


__all__ = ["get_llm", "get_llm_with_fallback"]
