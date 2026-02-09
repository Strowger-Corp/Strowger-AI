import os
from dotenv import load_dotenv
from app.core.orchestrator import run_workflow

# Load environment variables from .env file
load_dotenv()


def main():
    """Small CLI entry for manual runs during development.

    Reads simple env vars and runs the workflow using mock data by default.
    """
    intent = os.getenv("STROWGER_INTENT", "I want to stay healthy and fit tomorrow")
    top_k = int(os.getenv("STROWGER_TOP_K", "4"))

    results = run_workflow(
        context=intent,
        top_k=top_k,
        mode=os.getenv("STROWGER_MODE", "mock"),
        enable_embeddings=(os.getenv("STROWGER_EMBEDDING_MODE", "mock") != "mock"),
        enable_reasoning=(os.getenv("STROWGER_LLM_MODE", "mock") != "mock"),
    )

    for i, rec in enumerate(results, 1):
        print(f"{i}. {rec['text']} (score: {rec['_score']:.2%})")


if __name__ == "__main__":
    main()
