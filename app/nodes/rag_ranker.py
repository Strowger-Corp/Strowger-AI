"""RAG Ranker node for LangGraph workflow.

Handles multi-stage ranking with relevance, recency, and feedback weighting.
"""

from typing import List, Dict, Any, Optional
from app.core.rag import RetrievalResult, RAGRanker


def rank_by_relevance(
    results: List[RetrievalResult],
    weight_relevance: float = 0.7,
    weight_recency: float = 0.2,
    weight_feedback: float = 0.1,
    use_diversity: bool = False,
    top_k: Optional[int] = None,
) -> List[RetrievalResult]:
    """Rank results using multi-factor scoring."""
    ranker = RAGRanker(
        weight_relevance=weight_relevance,
        weight_recency=weight_recency,
        weight_feedback=weight_feedback,
    )
    
    ranked = ranker.rank_by_relevance(results)
    
    if use_diversity and top_k:
        ranked = ranker.rank_with_diversity(ranked, top_k)
    elif top_k:
        ranked = ranked[:top_k]
    
    return ranked


def rank_with_diversity(
    results: List[RetrievalResult],
    top_k: int = 5,
) -> List[RetrievalResult]:
    """Rank results with diversity consideration."""
    ranker = RAGRanker()
    return ranker.rank_with_diversity(results, top_k)


__all__ = [
    "rank_by_relevance",
    "rank_with_diversity",
]
