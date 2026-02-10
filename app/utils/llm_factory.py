from typing import Dict, Any
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_aws import ChatBedrock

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
        )
    elif provider == "bedrock":
        # AWS Bedrock provider - uses boto3 credentials from .env
        # Model should be inference profile ID (e.g., "us.anthropic.claude-3-5-sonnet-20241022-v2:0")
        import os
        region = config.get("region", os.getenv("AWS_REGION", "us-east-1"))

        # Use inference profile ID if model starts with "us." or "global."
        # Otherwise, assume it's a model ID and convert it
        model_id = model
        if not model_id.startswith("us.") and not model_id.startswith("global."):
            # Map common model names to inference profile IDs
            model_mapping = {
                "claude-3.5-sonnet": "us.anthropic.claude-3-5-sonnet-20241022-v2:0",
                "claude-3.5-haiku": "us.anthropic.claude-3-5-haiku-20241022-v1:0",
                "claude-3-sonnet": "us.anthropic.claude-3-sonnet-20240229-v1:0",
                "claude-3-haiku": "us.anthropic.claude-3-haiku-20240307-v1:0",
                "claude-sonnet-4": "us.anthropic.claude-sonnet-4-20250514-v1:0",
                "claude-sonnet-4.5": "us.anthropic.claude-sonnet-4-5-20250929-v1:0",
            }
            model_id = model_mapping.get(model, model)

        return ChatBedrock(
            model_id=model_id,
            region_name=region,
            model_kwargs={
                "temperature": temperature,
                "max_tokens": config.get("max_tokens", 4096)
            }
        )
    else:
        return ChatOpenAI(
            model=model,
            temperature=temperature,
            api_key=api_key
        )


__all__ = ["get_llm"]
