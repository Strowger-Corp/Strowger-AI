"""RAG (Retrieval-Augmented Generation) Pipeline for Strowger AI.

This module implements a Retrieval-Augmented Generation system that:
1. Retrieves relevant history items using embeddings or token matching
2. Ranks results by relevance and recency
3. Optionally augments with LLM reasoning
4. Returns enriched recommendations with context

RAG enables:
- Better context window utilization
- Multi-stage ranking (retrieve → rank → reason)
- Flexible combination of semantic and lexical search
- Feedback integration for continuous improvement
"""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class RetrievalResult:
    """Single item retrieved by RAG system."""
    item_id: str
    text: str
    score: float  # Combined relevance score (0-1)
    retrieval_score: float  # Initial retrieval score
    rank_score: float  # After ranking adjustments
    recency: float  # Time-based weight
    feedback_score: float  # User feedback contribution
    tags: List[str] = None
    metadata: Dict[str, Any] = None


@dataclass
class RAGContext:
    """Context for RAG pipeline execution."""
    query: str
    top_k: int = 5
    min_score: float = 0.0
    use_embeddings: bool = True
    use_feedback: bool = True
    user_id: str = None
    metadata: Dict[str, Any] = None


class RAGRetriever:
    """Retrieval component for RAG system.
    
    Handles:
    - Dense retrieval (embeddings)
    - Sparse retrieval (token/keyword matching)
    - Hybrid retrieval (combination)
    - Filtering by metadata
    """
    
    def __init__(self, recommender, vector_store=None, embedder=None):
        """Initialize RAG retriever.
        
        Args:
            recommender: PersonalHistoryRecommender instance
            vector_store: Optional vector store for dense retrieval
            embedder: Optional embedder for query encoding
        """
        self.recommender = recommender
        self.vector_store = vector_store
        self.embedder = embedder
    
    def retrieve_dense(
        self,
        query: str,
        top_k: int = 5,
        min_score: float = 0.0,
    ) -> List[RetrievalResult]:
        """Dense retrieval using embeddings.
        
        Args:
            query: User query/intent
            top_k: Number of results
            min_score: Minimum relevance threshold
            
        Returns:
            List of RetrievalResult sorted by score
        """
        if not self.vector_store or not self.embedder:
            return []
        
        try:
            # Embed query
            query_embedding = self.embedder.embed_text(query)
            
            # Search vector store
            results = self.vector_store.search(query_embedding, top_k=top_k)
            
            # Convert to RetrievalResult
            retrieval_results = []
            for item, score in results:
                if score >= min_score:
                    result = RetrievalResult(
                        item_id=item.get("id", "unknown"),
                        text=item.get("text", ""),
                        score=score,
                        retrieval_score=score,
                        rank_score=score,
                        recency=self._compute_recency(item),
                        feedback_score=self._compute_feedback_score(item),
                        tags=item.get("tags", []),
                        metadata=item
                    )
                    retrieval_results.append(result)
            
            return retrieval_results
        except Exception as e:
            print(f"Error in dense retrieval: {e}")
            return []
    
    def retrieve_sparse(
        self,
        query: str,
        top_k: int = 5,
        min_score: float = 0.0,
    ) -> List[RetrievalResult]:
        """Sparse retrieval using token matching.
        
        Args:
            query: User query/intent
            top_k: Number of results
            min_score: Minimum relevance threshold
            
        Returns:
            List of RetrievalResult sorted by score
        """
        recommendations = self.recommender.recommend(
            context=query,
            top_k=top_k,
            use_embeddings=False
        )
        
        retrieval_results = []
        for rec in recommendations:
            score = rec.get("_score", 0.0)
            if score >= min_score:
                result = RetrievalResult(
                    item_id=rec.get("id", "unknown"),
                    text=rec.get("text", ""),
                    score=score,
                    retrieval_score=score,
                    rank_score=score,
                    recency=self._compute_recency(rec),
                    feedback_score=self._compute_feedback_score(rec),
                    tags=rec.get("tags", []),
                    metadata=rec
                )
                retrieval_results.append(result)
        
        return retrieval_results
    
    def retrieve_hybrid(
        self,
        query: str,
        top_k: int = 5,
        min_score: float = 0.0,
        dense_weight: float = 0.6,
        sparse_weight: float = 0.4,
    ) -> List[RetrievalResult]:
        """Hybrid retrieval combining dense and sparse.
        
        Args:
            query: User query/intent
            top_k: Number of results
            min_score: Minimum relevance threshold
            dense_weight: Weight for dense retrieval scores
            sparse_weight: Weight for sparse retrieval scores
            
        Returns:
            Combined and ranked results
        """
        dense_results = self.retrieve_dense(query, top_k * 2, 0.0)
        sparse_results = self.retrieve_sparse(query, top_k * 2, 0.0)
        
        # Combine by item ID
        combined: Dict[str, RetrievalResult] = {}
        
        for result in dense_results:
            combined[result.item_id] = result
            result.score = result.retrieval_score * dense_weight
        
        for result in sparse_results:
            if result.item_id in combined:
                # Item in both - combine scores
                combined[result.item_id].score += result.retrieval_score * sparse_weight
                combined[result.item_id].retrieval_score = (
                    combined[result.item_id].retrieval_score * dense_weight +
                    result.retrieval_score * sparse_weight
                )
            else:
                # New item
                combined[result.item_id] = result
                result.score = result.retrieval_score * sparse_weight
        
        # Filter and sort
        results = [
            r for r in combined.values()
            if r.score >= min_score
        ]
        results.sort(key=lambda x: x.score, reverse=True)
        
        return results[:top_k]
    
    def retrieve(
        self,
        context: RAGContext,
        method: str = "hybrid",
    ) -> List[RetrievalResult]:
        """Main retrieval method.
        
        Args:
            context: RAG context with query and parameters
            method: "dense", "sparse", or "hybrid"
            
        Returns:
            List of retrieved and ranked results
        """
        if method == "dense":
            return self.retrieve_dense(
                context.query,
                context.top_k,
                context.min_score
            )
        elif method == "sparse":
            return self.retrieve_sparse(
                context.query,
                context.top_k,
                context.min_score
            )
        elif method == "hybrid":
            return self.retrieve_hybrid(
                context.query,
                context.top_k,
                context.min_score
            )
        else:
            raise ValueError(f"Unknown retrieval method: {method}")
    
    @staticmethod
    def _compute_recency(item: Dict[str, Any]) -> float:
        """Compute recency score (0-1, higher = more recent)."""
        try:
            ts_iso = item.get("timestamp", "")
            if not ts_iso:
                return 1.0
            ts = datetime.fromisoformat(ts_iso.replace("Z", "+00:00"))
            days = (datetime.now(timezone.utc) - ts).days
            return 1.0 / (1.0 + days / 365.0)
        except Exception:
            return 1.0
    
    @staticmethod
    def _compute_feedback_score(item: Dict[str, Any]) -> float:
        """Compute feedback contribution to score."""
        feedback = item.get("_feedback", {})
        acted = feedback.get("acted", 0)
        ignored = feedback.get("ignored", 0)
        # Laplace smoothing
        return (acted + 1) / (acted + ignored + 2)


class RAGRanker:
    """Ranking component for RAG system.
    
    Handles:
    - Multi-stage ranking
    - Feature combination (relevance, recency, feedback)
    - Diversity ranking
    - Custom scoring functions
    """
    
    @staticmethod
    def rank_by_relevance(
        results: List[RetrievalResult],
        weights: Dict[str, float] = None,
    ) -> List[RetrievalResult]:
        """Rank results by combined relevance score.
        
        Args:
            results: List of retrieval results
            weights: Optional weights for different factors
                {
                    "retrieval": 0.6,
                    "recency": 0.25,
                    "feedback": 0.15
                }
            
        Returns:
            Re-ranked results
        """
        if weights is None:
            weights = {
                "retrieval": 0.6,
                "recency": 0.25,
                "feedback": 0.15
            }
        
        # Normalize weights
        total = sum(weights.values())
        weights = {k: v / total for k, v in weights.items()}
        
        # Compute final score
        for result in results:
            result.score = (
                result.retrieval_score * weights.get("retrieval", 0) +
                result.recency * weights.get("recency", 0) +
                result.feedback_score * weights.get("feedback", 0)
            )
        
        # Sort
        results.sort(key=lambda x: x.score, reverse=True)
        return results
    
    @staticmethod
    def rank_with_diversity(
        results: List[RetrievalResult],
        top_k: int = 5,
        diversity_factor: float = 0.3,
    ) -> List[RetrievalResult]:
        """Rank with diversity consideration.
        
        Reduces likelihood of similar items appearing together.
        
        Args:
            results: List of retrieval results
            top_k: Number of final results
            diversity_factor: Weight for diversity (0-1)
            
        Returns:
            Diverse top-k results
        """
        if not results:
            return []
        
        ranked = []
        remaining = list(results)
        
        while remaining and len(ranked) < top_k:
            # Pick highest scoring remaining item
            best = remaining.pop(0)
            ranked.append(best)
            
            # Penalize similar items
            if ranked:
                for item in remaining:
                    # Simple similarity: shared tags
                    best_tags = set(best.tags or [])
                    item_tags = set(item.tags or [])
                    if best_tags and item_tags:
                        overlap = len(best_tags & item_tags) / len(best_tags | item_tags)
                        penalty = overlap * diversity_factor
                        item.score *= (1.0 - penalty)
                
                # Re-sort
                remaining.sort(key=lambda x: x.score, reverse=True)
        
        return ranked


class RAGAugmenter:
    """Augmentation component for RAG system.
    
    Enhances retrieval results with:
    - LLM-based reasoning
    - Context expansion
    - Relevance explanations
    - Answer synthesis
    """
    
    def __init__(self, llm_reasoner=None):
        """Initialize RAG augmenter.
        
        Args:
            llm_reasoner: Optional LLM reasoner for generating explanations
        """
        self.llm_reasoner = llm_reasoner
    
    def augment_with_reasoning(
        self,
        results: List[RetrievalResult],
        query: str,
    ) -> List[Dict[str, Any]]:
        """Augment results with LLM reasoning.
        
        Args:
            results: List of retrieval results
            query: Original user query
            
        Returns:
            Augmented results with reasoning
        """
        augmented = []
        
        for result in results:
            augmented_item = {
                "id": result.item_id,
                "text": result.text,
                "score": result.score,
                "tags": result.tags,
                "metadata": result.metadata or {}
            }
            
            # Add reasoning if available
            if self.llm_reasoner:
                try:
                    reasoning = self.llm_reasoner.reason(
                        query=query,
                        recommendation=result.text,
                        score=result.score
                    )
                    augmented_item["reasoning"] = reasoning
                except Exception as e:
                    print(f"Error in augmentation: {e}")
                    augmented_item["reasoning"] = None
            
            augmented.append(augmented_item)
        
        return augmented
    
    @staticmethod
    def create_context_summary(
        results: List[RetrievalResult],
        max_chars: int = 1000,
    ) -> str:
        """Create context summary from results.
        
        Args:
            results: List of retrieval results
            max_chars: Maximum characters for summary
            
        Returns:
            Context summary string
        """
        summary_parts = []
        total_chars = 0
        
        for i, result in enumerate(results, 1):
            part = f"{i}. {result.text} (score: {result.score:.1%})"
            if total_chars + len(part) <= max_chars:
                summary_parts.append(part)
                total_chars += len(part)
            else:
                break
        
        return "\n".join(summary_parts)


__all__ = [
    "RetrievalResult",
    "RAGContext",
    "RAGRetriever",
    "RAGRanker",
    "RAGAugmenter",
]
