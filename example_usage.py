#!/usr/bin/env python3
"""Example usage of the Personal History Recommendation Engine.

Shows:
1. Basic recommendations without reasoning (mock mode)
2. Recommendations with mock LLM reasoning (dev mode)
3. Embeddings-based semantic matching
4. How to switch to real LLM (Claude/OpenAI)
"""
from app.services import run_workflow


def example_1_basic_recommendations():
    """Basic recommendations without reasoning."""
    print("=" * 60)
    print("EXAMPLE 1: Basic Recommendations (Token-Based)")
    print("=" * 60)
    
    results = run_workflow(
        context="I need to schedule something for tomorrow morning",
        top_k=3,
        mode="mock",
        enable_reasoning=False,
    )
    
    for i, rec in enumerate(results, 1):
        print(f"\n{i}. {rec['text']}")
        print(f"   Score: {rec['_score']:.1%}")
        print(f"   Tags: {', '.join(rec.get('tags', []))}")


def example_2_with_embeddings():
    """Recommendations using semantic embeddings (mock mode)."""
    print("\n" + "=" * 60)
    print("EXAMPLE 2: Semantic Embeddings (Mock Mode)")
    print("=" * 60)
    print("Note: Using mock embeddings (deterministic hashing)")
    print("      For real embeddings, set STROWGER_EMBEDDING_MODE=real\n")
    
    results = run_workflow(
        context="morning yoga and fitness",
        top_k=3,
        mode="mock",
        enable_embeddings=True,
        embedding_mode="mock",
        vector_store_mode="mock",
    )
    
    for i, rec in enumerate(results, 1):
        print(f"\n{i}. {rec['text']}")
        print(f"   Combined Score: {rec['_score']:.1%}")
        print(f"   Embedding Score: {rec.get('_embedding_score', 'N/A'):.1%}")
        print(f"   Tags: {', '.join(rec.get('tags', []))}")


def example_3_comparison_tokens_vs_embeddings():
    """Show difference between token-based and embedding-based."""
    print("\n" + "=" * 60)
    print("EXAMPLE 3: Token-Based vs Embedding-Based Comparison")
    print("=" * 60)
    
    query = "morning workout routine"
    
    print(f"\nQuery: '{query}'")
    print("\n--- TOKEN-BASED (Simple Keyword Matching) ---")
    results_tokens = run_workflow(
        context=query,
        top_k=3,
        mode="mock",
        enable_embeddings=False,
    )
    
    for i, rec in enumerate(results_tokens, 1):
        print(f"{i}. {rec['text']} (score: {rec['_score']:.1%})")
    
    print("\n--- EMBEDDING-BASED (Semantic Matching) ---")
    results_embeddings = run_workflow(
        context=query,
        top_k=3,
        mode="mock",
        enable_embeddings=True,
        embedding_mode="mock",
    )
    
    for i, rec in enumerate(results_embeddings, 1):
        print(f"{i}. {rec['text']} (score: {rec['_score']:.1%})")


def example_4_with_embeddings_and_reasoning():
    """Full stack: embeddings + LLM reasoning."""
    print("\n" + "=" * 60)
    print("EXAMPLE 4: Embeddings + LLM Reasoning (Full Stack)")
    print("=" * 60)
    
    results = run_workflow(
        context="afternoon coffee break",
        top_k=2,
        mode="mock",
        enable_embeddings=True,
        embedding_mode="mock",
        enable_reasoning=True,
        llm_mode="mock",
    )
    
    for i, rec in enumerate(results, 1):
        print(f"\n{i}. {rec['text']}")
        print(f"   Score: {rec['_score']:.1%} (embedding: {rec.get('_embedding_score', 'N/A'):.1%})")
        print(f"   💭 Reasoning: {rec.get('reasoning', 'N/A')}")


def example_6_feedback_loop_demo():
    """Demonstrate recording feedback and its effect on ranking (mock MCP)."""
    print("\n" + "=" * 60)
    print("EXAMPLE 6: Feedback Loop Demo (Mock MCP)")
    print("=" * 60)
    
    # initial recommendations
    results = run_workflow(
        context="morning workout",
        top_k=5,
        mode="mock",
        enable_embeddings=False,
    )
    print("\nInitial ranking:")
    for i, r in enumerate(results, 1):
        print(f"{i}. {r['text']} (id: {r['id']}) score: {r['_score']:.2f}")

    # Record feedback via MCP
    from app.utils import get_mcp_server
    mcp = get_mcp_server(mode="mock")
    target_id = results[-1]["id"] if results else None
    if not target_id:
        print("No items to record feedback on.")
        return
    print(f"\nRecording 5 positive feedback actions on id={target_id}")
    # Persist feedback to mock MCP and update in-memory
    from app.core import PersonalHistoryRecommender
    history = mcp.get_user_history()
    recommender = PersonalHistoryRecommender(history)
    for _ in range(5):
        recommender.record_feedback(target_id, acted=True, persist=True, mcp=mcp)

    # New ranking after feedback
    new_results = recommender.recommend("morning workout", top_k=5)
    print("\nNew ranking after feedback:")
    for i, r in enumerate(new_results, 1):
        print(f"{i}. {r['text']} (id: {r['id']}) score: {r['_score']:.2f} feedback: {r.get('feedback')}")


def example_5_setup_real_embeddings():
    """Instructions for switching to real embeddings."""
    print("\n" + "=" * 60)
    print("EXAMPLE 5: Real Embeddings Setup (Production)")
    print("=" * 60)
    
    print("""
To use real semantic embeddings (sentence-transformers):

1. Install sentence-transformers:
   pip install sentence-transformers

2. Set environment variables:
   export STROWGER_EMBEDDING_MODE=real
   export STROWGER_EMBEDDING_MODEL=all-MiniLM-L6-v2  # or all-mpnet-base-v2

3. Then call (first time will download model ~100MB):
   results = run_workflow(
       context="morning yoga session",
       top_k=3,
       enable_embeddings=True,
       embedding_mode="real"
   )

Available models:
  - all-MiniLM-L6-v2       (fast, small, good quality) ← recommended
  - all-mpnet-base-v2      (slower, larger, better quality)
  - paraphrase-MiniLM-L6-v2 (for paraphrase detection)
  - all-distilroberta-v1   (lightweight)

Vector stores:
  - mock  (in-memory, perfect for dev)
  - chroma (persistent, for production)
    """)


def example_6_full_demo_with_mock_data_and_llm():
    """Complete end-to-end demo with mock data, embeddings, and LLM reasoning.
    
    This is the most realistic example showing:
    - Mock history data loaded from JSON
    - Embeddings for semantic matching (mock or real)
    - LLM for generating explanations (mock by default, easily switch to Claude/OpenAI)
    - Full workflow orchestration
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 6: Complete Demo with Embeddings + LLM + Mock Data")
    print("=" * 60)
    print("\nSetup:")
    print("  ✓ Data: Mock history (mock_history.json)")
    print("  ✓ Embeddings: Mock (deterministic hashing, free, instant)")
    print("  ✓ LLM: Mock (deterministic, free, no API keys needed)")
    print("\nTo use REAL embeddings/LLM instead, set env vars:")
    print("  export STROWGER_EMBEDDING_MODE=real")
    print("  export STROWGER_LLM_MODE=real")
    print("  export OPENAI_API_KEY=sk-...")
    print("  (or use ANTHROPIC_API_KEY for Claude)\n")
    
    # User's context/intent
    user_intent = "I want to stay healthy and fit tomorrow"
    
    print(f"User Intent: \"{user_intent}\"\n")
    print("Running recommendation workflow...\n")
    
    # Run workflow with embeddings and reasoning
    # Auto-detects from env vars: STROWGER_EMBEDDING_MODE, STROWGER_LLM_MODE, etc.
    results = run_workflow(
        context=user_intent,
        top_k=4,
        mode="mock",                          # Use mock MCP (loads mock_history.json)
        enable_embeddings=True,
        embedding_mode=None,                  # Auto-detect from STROWGER_EMBEDDING_MODE (default: mock)
        vector_store_mode="mock",             # In-memory vector store
        enable_reasoning=True,
        llm_mode=None,                        # Auto-detect from STROWGER_LLM_MODE (default: mock)
    )
    
    print("=" * 60)
    print("RECOMMENDATIONS")
    print("=" * 60)
    
    for i, rec in enumerate(results, 1):
        print(f"\n{i}. {rec['text']}")
        print(f"   Category: {rec.get('category', 'N/A')}")
        print(f"   Score: {rec['_score']:.1%}")
        
        # Show reasoning from either mock or real LLM
        if 'reasoning' in rec:
            print(f"   💭 Claude's take: {rec['reasoning']}")
        
        if 'tags' in rec:
            print(f"   Tags: {', '.join(rec['tags'])}")
    
    print("\n" + "=" * 60)
    print("To switch to REAL Claude/OpenAI:")
    print("=" * 60)
    print("""
1. Get an API key:
   - OpenAI: https://platform.openai.com/api-keys
   - Anthropic (Claude): https://console.anthropic.com/account/keys

2. Set environment variable and run again:
   export ANTHROPIC_API_KEY=sk-ant-...
   python3 example_usage.py
   
   OR for OpenAI:
   export OPENAI_API_KEY=sk-...
   python3 example_usage.py

3. The code automatically detects real API keys and uses them!
    """)


if __name__ == "__main__":
    example_1_basic_recommendations()
    example_2_with_embeddings()
    example_3_comparison_tokens_vs_embeddings()
    example_4_with_embeddings_and_reasoning()
    example_5_setup_real_embeddings()
    example_6_full_demo_with_mock_data_and_llm()
    
    print("\n" + "=" * 60)
    print("✓ All examples complete!")
    print("=" * 60)
