"""RAG Augmenter node for LangGraph workflow.

Handles LLM reasoning and context synthesis.
"""

from typing import List, Dict, Any, Optional
from app.core.rag import RetrievalResult, RAGAugmenter


def augment_with_reasoning(
    results: List[RetrievalResult],
    query: str,
    llm_reasoner=None,
) -> List[Dict[str, Any]]:
    """Add LLM reasoning to results."""
    if not llm_reasoner:
        # Return results without reasoning
        return [
            {
                "id": r.item_id,
                "text": r.text,
                "score": r.score,
                "tags": r.tags,
                "metadata": r.metadata,
            }
            for r in results
        ]
    
    augmenter = RAGAugmenter(llm_reasoner)
    augmented = augmenter.augment_with_reasoning(results, query)
    
    return augmented


def create_context_summary(
    results: List[RetrievalResult],
    llm_reasoner=None,
) -> str:
    """Create context summary from results."""
    if not results:
        return ""
    
    if not llm_reasoner:
        # Simple fallback
        return "\n".join([f"- {r.text}" for r in results])
    
    augmenter = RAGAugmenter(llm_reasoner)
    return augmenter.create_context_summary(results)


__all__ = [
    "augment_with_reasoning",
    "create_context_summary",
]
