from typing import Dict, Any
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langchain_google_genai import ChatGoogleGenerativeAI
from config import get_llm_reasoner

def get_llm(config: Dict[str, Any]) -> BaseChatModel:
    """
    Factory function to create LLM instances.
    
    TODO: Add more LLM providers as needed:
    - OpenAI
    - Anthropic
    - Google
    - Local models
    - Custom providers
    """
    provider = config.get("provider", "openai").lower()
    model = config.get("model", "gpt-4")
    temperature = config.get("temperature", 0.7)
    api_key = config.get("api_key")
    base_url = config.get("base_url", "http://127.0.0.1:11434")
    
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
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=model,
            base_url=base_url,
            temperature=temperature,
        )
    else:
        # Default to OpenAI
        return ChatOpenAI(
            model=model,
            temperature=temperature,
            api_key=api_key
        )



def get_llm(provider: str = None, mode: str = None):
    return get_llm_reasoner(mode=mode, provider=provider)

__all__ = ["get_llm"]
