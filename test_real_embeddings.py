import os
import sys
sys.path.insert(0, '.')

from dotenv import load_dotenv
load_dotenv('.env.test-real', override=True)

from app.core.orchestrator import run_workflow
from app.utils.config import get_config

config = get_config()

print("\n" + "=" * 80)
print("TESTING REAL EMBEDDINGS MODE")
print("=" * 80)
print("\nCurrent Configuration:")
print(f"  🧠 Embedding Mode:  {config['embedding_mode']}")
print(f"  Embedding Model:    {config['embedding_model']}\n")

user_intent = "I want to drink coffee"
print(f"User Intent: \"{user_intent}\"\n")

results = run_workflow(
    context=user_intent,
    top_k=3,
    mode="mock",
    enable_embeddings=True,
    embedding_mode="real",  # Force real
    enable_reasoning=False,  # Disable to keep output focused
    llm_mode="mock",
)

print("\nTop 3 Recommendations:")
for i, rec in enumerate(results, 1):
    print(f"\n{i}. {rec['text']}")
    print(f"   Score: {rec['_score']:.1%}")

print("\n" + "=" * 80)
