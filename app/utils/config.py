import os
from typing import Union

from app.services.mcp_servers import MockSupabaseMCPServer, SupabaseMCPServer
from app.utils.llm_reasoner import MockLLMReasoner, RealLLMReasoner
from app.services.embeddings import MockEmbedder, RealEmbedder
from app.services.embeddings import MockVectorStore, ChromaVectorStore


def apply_preset_mode(preset: str = None) -> None:
    """Apply a preset mode (mock/real/semantic-dev) to env vars."""
    if preset is None:
        preset = os.getenv("STROWGER_MODE_PRESET", "").lower()

    if not preset:
        return  # No preset specified, use individual env vars

    if preset == "mock":
        os.environ["STROWGER_MODE"] = "mock"
        os.environ["STROWGER_LLM_MODE"] = "mock"
        os.environ["STROWGER_EMBEDDING_MODE"] = "mock"
        os.environ["STROWGER_VECTOR_STORE"] = "mock"
    elif preset == "real":
        os.environ["STROWGER_MODE"] = "real"
        os.environ["STROWGER_LLM_MODE"] = "real"
        os.environ["STROWGER_EMBEDDING_MODE"] = "real"
        os.environ["STROWGER_VECTOR_STORE"] = "chroma"
        os.environ["STROWGER_LLM_PROVIDER"] = os.getenv("STROWGER_LLM_PROVIDER", "anthropic")
        os.environ["STROWGER_EMBEDDING_MODEL"] = os.getenv("STROWGER_EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    elif preset == "semantic-dev":
        os.environ["STROWGER_MODE"] = "mock"
        os.environ["STROWGER_LLM_MODE"] = "mock"
        os.environ["STROWGER_EMBEDDING_MODE"] = "real"
        os.environ["STROWGER_VECTOR_STORE"] = "mock"
    else:
        raise ValueError(f"Unknown preset: {preset}. Use 'mock', 'real', or 'semantic-dev'.")


def get_config() -> dict:
    """Get current config as a dict."""
    apply_preset_mode()  # Apply preset if set
    return {
        "mode": os.getenv("STROWGER_MODE", "mock"),
        "llm_mode": os.getenv("STROWGER_LLM_MODE", "mock"),
        "llm_provider": os.getenv("STROWGER_LLM_PROVIDER", "anthropic"),
        "embedding_mode": os.getenv("STROWGER_EMBEDDING_MODE", "mock"),
        "embedding_model": os.getenv("STROWGER_EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
        "vector_store": os.getenv("STROWGER_VECTOR_STORE", "mock"),
    }


def get_mcp_server(
    mode: str = None,
    user_id: str = None,
    mock_data_path: str = None,
) -> Union[MockSupabaseMCPServer, SupabaseMCPServer]:
    """Get the appropriate MCP server (mock or real)."""
    apply_preset_mode()

    if mode is None:
        mode = os.getenv("STROWGER_MODE", "mock").lower()

    if mode == "mock":
        return MockSupabaseMCPServer(data_path=mock_data_path, user_id=user_id)
    elif mode == "real":
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_ANON_KEY")
        if not url or not key:
            raise ValueError(
                "SUPABASE_URL and SUPABASE_ANON_KEY env vars required for mode='real'"
            )
        return SupabaseMCPServer(url=url, key=key, user_id=user_id)
    else:
        raise ValueError(f"Unknown mode: {mode}. Use 'mock' or 'real'.")


def get_llm_reasoner(
    mode: str = None,
    provider: str = None,
) -> Union[MockLLMReasoner, RealLLMReasoner]:
    """Get the appropriate LLM reasoner (mock or real)."""
    if mode is None:
        mode = os.getenv("STROWGER_LLM_MODE", "mock").lower()

    if mode == "mock":
        return MockLLMReasoner()
    elif mode == "real":
        if provider is None:
            provider = os.getenv("STROWGER_LLM_PROVIDER", "anthropic").lower()
        return RealLLMReasoner(provider=provider)
    else:
        raise ValueError(f"Unknown LLM mode: {mode}. Use 'mock' or 'real'.")


def get_embedder(
    mode: str = None,
    model_name: str = None,
) -> Union[MockEmbedder, RealEmbedder]:
    """Get the appropriate embedder (mock or real)."""
    if mode is None:
        mode = os.getenv("STROWGER_EMBEDDING_MODE", "mock").lower()

    if mode == "mock":
        return MockEmbedder()
    elif mode == "real":
        if model_name is None:
            model_name = os.getenv("STROWGER_EMBEDDING_MODEL", "all-MiniLM-L6-v2")
        return RealEmbedder(model_name=model_name)
    else:
        raise ValueError(f"Unknown embedding mode: {mode}. Use 'mock' or 'real'.")


def get_vector_store(
    embedder=None,
    mode: str = None,
) -> Union[MockVectorStore, ChromaVectorStore]:
    """Get the appropriate vector store (mock/chroma/supabase)."""
    if embedder is None:
        embedder = get_embedder()

    if mode is None:
        mode = os.getenv("STROWGER_VECTOR_STORE", "mock").lower()

    if mode == "mock":
        return MockVectorStore(embedder)
    elif mode == "chroma":
        return ChromaVectorStore(embedder)
    elif mode == "supabase":
        return ChromaVectorStore(embedder)
    else:
        raise ValueError(f"Unknown vector store mode: {mode}. Use 'mock', 'chroma', or 'supabase'.")

__all__ = ["get_mcp_server", "get_llm_reasoner", "get_embedder", "get_vector_store", "apply_preset_mode", "get_config"]
