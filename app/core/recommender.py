"""Core recommender engine"""
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional


class PersonalHistoryRecommender:
    """History-based recommender with token-based and embedding-based scoring.

    Can use either simple token overlap or semantic embeddings for matching.
    Token-based: fast, no ML deps
    Embedding-based: slower, more accurate semantic matching
    """

    def __init__(self, history: List[Dict[str, Any]], vector_store=None):
        """
        Args:
            history: list of dicts with keys: id, text, timestamp (ISO str), tags (opt)
            vector_store: Optional vector store for embedding-based search
        """
        self.history = [dict(item) for item in history]
        self.vector_store = vector_store
        
        # If vector store provided, populate it with history
        if self.vector_store is not None:
            self.vector_store.add_items(self.history)

    @staticmethod
    def _tokens(text: str):
        return [t for t in text.lower().split()]

    @staticmethod
    def _recency_weight(ts_iso: str):
        try:
            ts = datetime.fromisoformat(ts_iso.replace("Z", "+00:00"))
        except Exception:
            return 1.0
        days = (datetime.now(timezone.utc) - ts).days
        # weight in (0,1], recent -> closer to 1
        return 1.0 / (1.0 + days / 365.0)

    def _score_item_token_based(self, context: str, item: Dict[str, Any]) -> float:
        """Score using token overlap + recency (baseline)."""
        ctx_tokens = set(self._tokens(context))
        item_tokens = set(self._tokens(item.get("text", "")))
        if not ctx_tokens or not item_tokens:
            overlap = 0
        else:
            overlap = len(ctx_tokens & item_tokens) / float(len(ctx_tokens | item_tokens))
        recency = self._recency_weight(item.get("timestamp", ""))
        return overlap * 0.8 + recency * 0.2

    def recommend(
        self,
        context: str,
        top_k: int = 3,
        use_embeddings: bool = False,
    ) -> List[Dict[str, Any]]:
        """Get top-k recommendations.
        
        Args:
            context: Query context
            top_k: Number of recommendations to return
            use_embeddings: If True, use vector store (if available). If False, use tokens.
            
        Returns:
            List of recommendations with scores
        """
        # Use embeddings if requested and available
        if use_embeddings and self.vector_store is not None:
            results = self.vector_store.search(context, top_k=top_k)
            # Merge embedding score with recency
            for item in results:
                recency = self._recency_weight(item.get("timestamp", ""))
                embedding_score = item.get("_embedding_score", 0.5)
                # Combine embedding similarity (60%), recency (25%), feedback (15%)
                feedback_factor = 0.5
                fb = item.get("feedback", {}) or {}
                acted = fb.get("acted", 0)
                ignored = fb.get("ignored", 0)
                # Bayesian-ish smoothing to compute feedback preference in [0,1]
                feedback_factor = (acted + 1) / (acted + ignored + 2)
                combined_score = embedding_score * 0.6 + recency * 0.25 + feedback_factor * 0.15
                item["_score"] = round(combined_score, 4)
                # Keep embedding score for transparency
                item["_embedding_score"] = round(embedding_score, 4)
            return results
        
        # Fall back to token-based scoring
        scored = []
        for item in self.history:
            score = self._score_item_token_based(context, item)
            # incorporate feedback into token-based score
            fb = item.get("feedback", {}) or {}
            acted = fb.get("acted", 0)
            ignored = fb.get("ignored", 0)
            feedback_factor = (acted + 1) / (acted + ignored + 2)
            # weight: token overlap 75%, recency 15%, feedback 10%
            base_recency = self._recency_weight(item.get("timestamp", ""))
            score = score * 0.75 + base_recency * 0.15 + feedback_factor * 0.10
            scored.append((score, item))
        scored.sort(key=lambda x: x[0], reverse=True)
        results = [dict(item) for score, item in scored[:top_k]]
        for i, (score, _) in enumerate(scored[:top_k]):
            results[i]["_score"] = round(score, 4)
        return results

    def record_feedback(self, item_id: str, acted: bool, persist: bool = False, mcp=None) -> bool:
        """Record user feedback on a recommendation.

        Args:
            item_id: id of the history item
            acted: whether user acted on the recommendation (True) or ignored (False)
            persist: if True and `mcp` provided, persist feedback via MCP server
            mcp: optional MCP server object with `save_feedback(item_id, feedback)`
        """
        for item in self.history:
            if str(item.get("id")) == str(item_id):
                fb = item.get("feedback", {"acted": 0, "ignored": 0})
                if acted:
                    fb["acted"] = fb.get("acted", 0) + 1
                else:
                    fb["ignored"] = fb.get("ignored", 0) + 1
                item["feedback"] = fb
                # optionally persist via MCP
                if persist and mcp is not None:
                    try:
                        mcp.save_feedback(item_id, fb)
                    except Exception:
                        # ignore persistence errors during local runs
                        pass
                return True
        return False

__all__ = ["PersonalHistoryRecommender"]
