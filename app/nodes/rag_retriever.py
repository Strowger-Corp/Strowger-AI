"""RAG Retriever node for LangGraph workflow.

Handles dense, sparse, and hybrid retrieval from vector stores.
"""

from typing import List, Dict, Any, Optional
from app.core.rag import RAGContext, RetrievalResult


def retrieve_dense(
    query: str,
    vector_store,
    top_k: int = 5,
    user_id: Optional[str] = None,
) -> List[RetrievalResult]:
    """Retrieve using dense embeddings (semantic search)."""
    from app.core.rag import RAGRetriever
    
    retriever = RAGRetriever(vector_store, vector_store.embedder)
    context = RAGContext(
        query=query,
        top_k=top_k,
        use_embeddings=True,
        user_id=user_id,
    )
    return retriever.retrieve(context, method="dense")


def retrieve_sparse(
    query: str,
    vector_store,
    top_k: int = 5,
    user_id: Optional[str] = None,
) -> List[RetrievalResult]:
    """Retrieve using sparse matching (token-based)."""
    from app.core.rag import RAGRetriever
    
    retriever = RAGRetriever(vector_store, vector_store.embedder)
    context = RAGContext(
        query=query,
        top_k=top_k,
        use_embeddings=False,
        user_id=user_id,
    )
    return retriever.retrieve(context, method="sparse")


def retrieve_hybrid(
    query: str,
    vector_store,
    top_k: int = 5,
    user_id: Optional[str] = None,
) -> List[RetrievalResult]:
    """Retrieve using hybrid method (dense + sparse combined)."""
    from app.core.rag import RAGRetriever
    
    retriever = RAGRetriever(vector_store, vector_store.embedder)
    context = RAGContext(
        query=query,
        top_k=top_k,
        use_embeddings=True,
        use_feedback=True,
        user_id=user_id,
    )
    return retriever.retrieve(context, method="hybrid")


__all__ = [
    "retrieve_dense",
    "retrieve_sparse",
    "retrieve_hybrid",
]
