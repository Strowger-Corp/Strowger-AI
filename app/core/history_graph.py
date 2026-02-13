"""History Graph — Enriched Embedding pipeline for user history items.
"""

import os
import json
import logging
from typing import TypedDict, List, Dict, Any, Optional

from langgraph.graph import StateGraph, END

from app.services.bedrock import BedrockService, BedrockModels
from app.services.mcp.tools import create_history
from app.utils.config import get_embedder

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Graph State
# ---------------------------------------------------------------------------

class HistoryState(TypedDict):
    user_id: str
    original_text: str
    extracted_features: Dict[str, Any]
    enriched_text: str
    embedding: List[float]


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

def extract_features_node(state: HistoryState) -> dict:
    """Use Real LLM (Amazon Bedrock) to extract structured features from text."""
    text = state["original_text"]

    prompt = (
        "Analyze the following user history entry and extract contextual features.\n\n"
        f'Entry: "{text}"\n\n'
        "Extract the following features:\n"
        "- mood: The emotional tone (e.g., \"happy\", \"stressed\", \"neutral\", "
        "\"excited\", \"tired\")\n"
        "- day_of_week: If mentioned or implied (e.g., \"Monday\", \"weekend\", "
        "null if unknown)\n"
        "- time_of_day: If mentioned or implied (e.g., \"morning\", \"afternoon\", "
        "\"evening\", \"night\", null if unknown)\n"
        "- season: If mentioned or implied (e.g., \"summer\", \"winter\", \"spring\", "
        "\"fall\", null if unknown)\n"
        "- calendar_status: If the person seems busy/free (e.g., \"busy\", \"free\", "
        "\"moderate\", null if unknown)\n\n"
        "Return ONLY valid JSON with these exact keys. Example:\n"
        '{"mood": "happy", "day_of_week": "Monday", "time_of_day": "morning", '
        '"season": "summer", "calendar_status": "busy"}\n\n'
        "Use null for any feature that cannot be determined from the text."
    )

    try:
        bedrock = BedrockService()
        response = bedrock.generate_text(
            prompt=prompt,
            model_id=BedrockModels.CLAUDE_3_5_HAIKU.model_id,
            max_tokens=256,
            temperature=0.1,
        )

        response_text = response.get("text", "").strip()

        # Strip markdown code fences if present
        if response_text.startswith("```json"):
            response_text = response_text[7:]
        if response_text.startswith("```"):
            response_text = response_text[3:]
        if response_text.endswith("```"):
            response_text = response_text[:-3]

        features = json.loads(response_text.strip())

        # Keep only the expected keys
        valid_keys = {"mood", "day_of_week", "time_of_day", "season", "calendar_status"}
        features = {k: v for k, v in features.items() if k in valid_keys}

        logger.info(f"Extracted features: {features}")
        return {"extracted_features": features}

    except Exception as e:
        logger.error(f"Feature extraction failed: {e}")
        return {"extracted_features": {}}


def enrich_text_node(state: HistoryState) -> dict:
    """Concatenate original text with extracted features into enriched text."""
    original = state["original_text"]
    features = state.get("extracted_features") or {}

    # Build feature string from non-null features
    feature_parts = []
    for key, value in features.items():
        if value is not None:
            label = key.replace("_", " ").title()
            feature_parts.append(f"{label}: {value}")

    if feature_parts:
        enriched = f"{original} [{'; '.join(feature_parts)}]"
    else:
        enriched = original

    logger.info(f"Enriched text: {enriched[:120]}...")
    return {"enriched_text": enriched}


def generate_embedding_node(state: HistoryState) -> dict:
    """Generate embedding for the enriched text using all-MiniLM-L6-v2."""
    embedder = get_embedder(mode=os.getenv("STROWGER_EMBEDDING_MODE", "real"))

    text = state["enriched_text"]
    vector = None

    # Try project-specific interface first, then common alternatives
    if hasattr(embedder, "embed_text"):
        vector = embedder.embed_text(text)
    elif hasattr(embedder, "embed_query"):
        vector = embedder.embed_query(text)
    elif hasattr(embedder, "encode"):
        vector = embedder.encode(text)
    else:
        raise AttributeError(
            f"Embedder {type(embedder).__name__} has no compatible method "
            "(.embed_text, .embed_query, .encode)"
        )

    # Convert numpy array to Python list if necessary
    if hasattr(vector, "tolist"):
        vector = vector.tolist()

    logger.info(f"Generated enriched embedding of dimension {len(vector)}")
    return {"embedding": vector}


def save_history_node(state: HistoryState) -> dict:
    """Save to Supabase user_history table.

    CRITICAL: Insert original_text + extracted_features (in metadata column),
    but associate the embedding of the enriched text.
    """
    try:
        create_history(
            user_id=state["user_id"],
            text=state["original_text"],
            metadata=state.get("extracted_features") or {},
            embedding=state.get("embedding"),
        )
        logger.info(f"Saved history for user {state['user_id']} with enriched embedding")
    except Exception as e:
        logger.error(f"History save failed: {e}")

    return state


# ---------------------------------------------------------------------------
# Graph Construction
# ---------------------------------------------------------------------------

def create_history_graph():
    """Build the Enriched Embedding history processing graph.

    Flow: extract_features → enrich_text → generate_embedding → save_history
    """
    workflow = StateGraph(HistoryState)

    workflow.add_node("extract_features", extract_features_node)
    workflow.add_node("enrich_text", enrich_text_node)
    workflow.add_node("generate_embedding", generate_embedding_node)
    workflow.add_node("save_history", save_history_node)

    workflow.set_entry_point("extract_features")
    workflow.add_edge("extract_features", "enrich_text")
    workflow.add_edge("enrich_text", "generate_embedding")
    workflow.add_edge("generate_embedding", "save_history")
    workflow.add_edge("save_history", END)

    return workflow.compile()


history_app = create_history_graph()
