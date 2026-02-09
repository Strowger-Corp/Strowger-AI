import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.recommender import PersonalHistoryRecommender
from app.services.mcp_servers import MockSupabaseMCPServer
from app.core.orchestrator import run_workflow
from app.utils.llm_reasoner import MockLLMReasoner
from app.services.embeddings import MockEmbedder, RealEmbedder, cosine_similarity, MockVectorStore


def test_recommend_orders_by_relevance():
    """Test that recommendations are ordered by relevance using mock Supabase."""
    data_path = os.path.join(os.path.dirname(__file__), "..", "data", "mock_history.json")
    data_path = os.path.abspath(data_path)
    mcp = MockSupabaseMCPServer(data_path=data_path)
    history = mcp.get_user_history()
    rec = PersonalHistoryRecommender(history)
    # context strongly matches the evening workout entry (id 3)
    results = rec.recommend("Evening workout routine", top_k=2)
    assert len(results) == 2
    assert results[0]["id"] == "3"


def test_feedback_recording():
    """Test that feedback is recorded and persisted in mock."""
    data_path = os.path.join(os.path.dirname(__file__), "..", "data", "mock_history.json")
    data_path = os.path.abspath(data_path)
    mcp = MockSupabaseMCPServer(data_path=data_path)
    history = mcp.get_user_history()
    rec = PersonalHistoryRecommender(history)
    ok = rec.record_feedback("2", acted=True)
    assert ok is True
    # feedback should be present in in-memory history
    for it in rec.history:
        if it.get("id") == "2":
            assert it.get("feedback", {}).get("acted", 0) >= 1


def test_workflow_with_mock():
    """Test the full workflow using mock MCP."""
    results = run_workflow(
        context="Morning appointment schedule",
        top_k=2,
        mode="mock",
    )
    assert len(results) <= 2
    assert all("_score" in r for r in results)


def test_mcp_add_history_item():
    """Test adding a new history item via mock MCP."""
    data_path = os.path.join(os.path.dirname(__file__), "..", "data", "test_history.json")
    data_path = os.path.abspath(data_path)
    # Clean up if exists
    if os.path.exists(data_path):
        os.remove(data_path)
    mcp = MockSupabaseMCPServer(data_path=data_path)
    item = mcp.add_history_item(
        text="Test activity",
        tags=["test"]
    )
    assert item is not None
    assert item["text"] == "Test activity"
    assert item["tags"] == ["test"]
    # Verify it was saved
    history = mcp.get_user_history()
    assert len(history) == 1
    # Clean up
    if os.path.exists(data_path):
        os.remove(data_path)


def test_mock_llm_reasoning():
    """Test that mock LLM generates reasonable explanations."""
    llm = MockLLMReasoner()
    rec = {
        "id": "1",
        "text": "Morning dentist appointment",
        "tags": ["health", "appointment"],
    }
    reasoning = llm.generate_reasoning(
        recommendation=rec,
        context="morning appointment",
        score=0.75
    )
    assert reasoning is not None
    assert "confidence" in reasoning.lower()
    assert "75" in reasoning  # Check for score value
    assert "health" in reasoning


def test_workflow_with_mock_reasoning():
    """Test workflow with LLM reasoning enabled (mock mode)."""
    results = run_workflow(
        context="Evening workout",
        top_k=2,
        mode="mock",
        enable_reasoning=True,
        llm_mode="mock",
    )
    assert len(results) <= 2
    for rec in results:
        assert "reasoning" in rec
        assert isinstance(rec["reasoning"], str)
        assert len(rec["reasoning"]) > 0


def test_mock_embedder():
    """Test that mock embedder generates deterministic embeddings."""
    embedder = MockEmbedder()
    
    # Same text should produce same embedding
    emb1 = embedder.embed_text("morning yoga session")
    emb2 = embedder.embed_text("morning yoga session")
    assert emb1 == emb2
    
    # Different texts should produce different embeddings
    emb3 = embedder.embed_text("evening running club")
    assert emb1 != emb3
    
    # Check dimension
    assert len(emb1) == 384


def test_cosine_similarity():
    """Test cosine similarity computation."""
    # Identical vectors should have similarity 1.0
    vec = [1.0, 0.0, 0.0]
    sim = cosine_similarity(vec, vec)
    assert abs(sim - 1.0) < 0.01
    
    # Orthogonal vectors should have similarity ~0.5 (normalized to [0,1])
    vec1 = [1.0, 0.0]
    vec2 = [0.0, 1.0]
    sim = cosine_similarity(vec1, vec2)
    assert sim < 0.6


def test_mock_vector_store():
    """Test mock vector store with embeddings."""
    embedder = MockEmbedder()
    store = MockVectorStore(embedder)
    
    items = [
        {"id": "1", "text": "Morning yoga session", "tags": ["fitness"]},
        {"id": "2", "text": "Evening running club", "tags": ["fitness"]},
        {"id": "3", "text": "Dentist appointment", "tags": ["health"]},
    ]
    
    store.add_items(items)
    
    # Search should return items
    results = store.search("yoga class", top_k=2)
    assert len(results) <= 2
    assert all("_embedding_score" in r for r in results)


def test_workflow_with_mock_embeddings():
    """Test workflow with embeddings enabled (mock mode)."""
    results = run_workflow(
        context="morning fitness activity",
        top_k=3,
        mode="mock",
        enable_embeddings=True,
        embedding_mode="mock",
        vector_store_mode="mock",
    )
    
    assert len(results) <= 3
    for rec in results:
        assert "_score" in rec
        assert "_embedding_score" in rec


def test_embeddings_vs_tokens():
    """Compare embedding-based vs token-based recommendations."""
    data_path = os.path.join(os.path.dirname(__file__), "..", "data", "mock_history.json")
    data_path = os.path.abspath(data_path)
    mcp = MockSupabaseMCPServer(data_path=data_path)
    history = mcp.get_user_history()
    
    # Token-based
    rec_tokens = PersonalHistoryRecommender(history)
    results_tokens = rec_tokens.recommend("morning yoga", top_k=3, use_embeddings=False)
    
    # Embedding-based
    embedder = MockEmbedder()
    store = MockVectorStore(embedder)
    rec_embeddings = PersonalHistoryRecommender(history, vector_store=store)
    results_embeddings = rec_embeddings.recommend("morning yoga", top_k=3, use_embeddings=True)
    
    # Both should return results
    assert len(results_tokens) > 0
    assert len(results_embeddings) > 0
    
    # Results might be different (expected!)
    # Just verify both have required fields
    for r in results_tokens:
        assert "_score" in r
    for r in results_embeddings:
        assert "_score" in r
        assert "_embedding_score" in r


def test_feedback_influences_ranking():
    """Verify that recording feedback increases an item's relative ranking."""
    data_path = os.path.join(os.path.dirname(__file__), "..", "data", "mock_history.json")
    data_path = os.path.abspath(data_path)
    mcp = MockSupabaseMCPServer(data_path=data_path)
    history = mcp.get_user_history()

    # Create recommender and get initial ranking for a target id
    rec = PersonalHistoryRecommender(history)
    baseline = rec.recommend("morning workout", top_k=5)
    # pick an item to boost (choose id '3' if present)
    target_id = "3"
    ranks_before = [r.get("id") for r in baseline]

    # Record feedback acted=True several times
    for _ in range(5):
        rec.record_feedback(target_id, acted=True)

    after = rec.recommend("morning workout", top_k=5)
    ranks_after = [r.get("id") for r in after]

    # Expect target to move up or at least be present
    assert target_id in ranks_after
    # If it wasn't at top before, it should be higher or equal now
    if target_id in ranks_before:
        assert ranks_after.index(target_id) <= ranks_before.index(target_id)
