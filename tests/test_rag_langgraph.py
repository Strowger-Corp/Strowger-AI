"""Integration tests for RAG + LangGraph orchestration.

These tests verify the LangGraph orchestrator state machine and node functions.
More comprehensive tests can be added after integration with actual RAG components.
"""

import pytest
from app.core.rag import RAGRetriever, RAGRanker, RAGAugmenter, RAGContext
from app.core.orchestrator import LANGGRAPH_AVAILABLE

if not LANGGRAPH_AVAILABLE:
    pytest.skip("LangGraph not available", allow_module_level=True)

from app.core.orchestrator import LangGraphOrchestrator, GraphState, QueryType
from app.services.embeddings import MockEmbedder, MockVectorStore
from app.utils.llm_reasoner import MockLLMReasoner


@pytest.fixture
def mock_vector_store():
    """Create mock vector store."""
    embedder = MockEmbedder()
    store = MockVectorStore(embedder)
    
    # Add sample items using add_items method
    store.add_items([
        {"id": "item1", "text": "Python is a programming language"},
        {"id": "item2", "text": "Machine learning uses algorithms"},
        {"id": "item3", "text": "Deep learning is a subset of ML"},
    ])
    
    return store


@pytest.fixture
def rag_components(mock_vector_store):
    """Create RAG components."""
    retriever = RAGRetriever(mock_vector_store, mock_vector_store.embedder)
    ranker = RAGRanker  # RAGRanker is a class with static methods
    llm_reasoner = MockLLMReasoner()
    augmenter = RAGAugmenter(llm_reasoner)
    
    return {
        "retriever": retriever,
        "ranker": ranker,
        "augmenter": augmenter,
        "llm_reasoner": llm_reasoner,
    }


@pytest.fixture
def orchestrator(rag_components):
    """Create orchestrator."""
    return LangGraphOrchestrator(
        rag_retriever=rag_components["retriever"],
        rag_ranker=rag_components["ranker"],
        rag_augmenter=rag_components["augmenter"],
        llm_reasoner=rag_components["llm_reasoner"],
    )


class TestGraphState:
    """Test GraphState data structure."""
    
    def test_state_initialization(self):
        """Test basic state initialization."""
        state = GraphState(query="test query", user_id="user1")
        
        assert state.query == "test query"
        assert state.user_id == "user1"
        assert state.top_k == 5
        assert state.retrieved_items == []
        assert state.ranked_items == []
        assert state.reasoning_results == []
    
    def test_state_configuration(self):
        """Test state with configuration options."""
        state = GraphState(
            query="test",
            user_id="user1",
            top_k=10,
            use_embeddings=False,
            use_feedback=False,
            use_reasoning=False,
        )
        
        assert state.top_k == 10
        assert state.use_embeddings is False
        assert state.use_feedback is False
        assert state.use_reasoning is False


class TestPreprocessNode:
    """Test preprocessing node."""
    
    def test_query_classification_recommendation(self, orchestrator):
        """Test query classification for recommendation."""
        result = orchestrator._node_preprocess(
            GraphState(query="What books should I read", user_id="user1")
        )
        
        assert result.query_type == QueryType.RECOMMENDATION
        assert result.started_at is not None
    
    def test_query_classification_search(self, orchestrator):
        """Test query classification for search."""
        result = orchestrator._node_preprocess(
            GraphState(query="search for Python", user_id="user1")
        )
        
        assert result.query_type == QueryType.SEARCH
    
    def test_query_classification_clarification(self, orchestrator):
        """Test query classification for clarification."""
        result = orchestrator._node_preprocess(
            GraphState(query="What is machine learning?", user_id="user1")
        )
        
        assert result.query_type == QueryType.CLARIFICATION


class TestFinalizeNode:
    """Test finalize node."""
    
    def test_finalization(self, orchestrator):
        """Test result finalization."""
        state = GraphState(
            query="test",
            user_id="user1",
            retrieved_items=[],
            ranked_items=[],
            reasoning_results=[]
        )
        state.started_at = __import__("datetime").datetime.now()
        
        result = orchestrator._node_finalize(state)
        
        assert result.completed_at is not None
        assert "duration_seconds" in result.metadata


class TestOrchestratorBasic:
    """Test basic orchestrator functionality."""
    
    def test_orchestrator_creation(self, orchestrator):
        """Test orchestrator can be created."""
        assert orchestrator is not None
        assert orchestrator.graph is not None
    
    def test_orchestrator_without_components(self):
        """Test orchestrator works without components (graceful degradation)."""
        orch = LangGraphOrchestrator()
        assert orch is not None
        assert orch.graph is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
