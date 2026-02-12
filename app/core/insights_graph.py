"""Insights Graph — Proactive Notes-Driven Personalization & Insights.

Reasons over user history (with enriched metadata) and notes/preferences
to generate actionable suggestions the user never explicitly asked for.

Flow:
    fetch_context → aggregate_patterns → generate_insight → formulate_action
"""

import json
import logging
from datetime import datetime, timedelta
from typing import TypedDict, List, Dict, Any

from langgraph.graph import StateGraph, END

from app.services.bedrock import BedrockService, BedrockModels
from app.services.mcp.tools import fetch_notes, fetch_preferences, _get_supabase
from app.utils.config import get_mcp_server

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Graph State
# ---------------------------------------------------------------------------

class InsightsState(TypedDict):
    user_id: str
    fetched_history: List[Dict[str, Any]]
    fetched_notes: List[Dict[str, Any]]
    fetched_preferences: List[Dict[str, Any]]
    aggregated_patterns: str
    generated_insight: str
    suggested_action: str


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

def fetch_context_node(state: InsightsState) -> dict:
    """Fetch last 30 days of history (limit 50), all notes, and all preferences."""
    user_id = state["user_id"]

    # --- History (last 30 days, limit 50) ---
    history = []
    client = _get_supabase()
    if client:
        thirty_days_ago = (datetime.utcnow() - timedelta(days=30)).isoformat()
        response = (
            client.table("user_history")
            .select("*")
            .eq("user_id", user_id)
            .gte("created_at", thirty_days_ago)
            .order("created_at", desc=True)
            .limit(50)
            .execute()
        )
        history = response.data or []
    else:
        # Fallback: use MCP server (mock or real based on env)
        mcp = get_mcp_server(user_id=user_id)
        history = mcp.get_user_history()[:50]

    # --- Notes & Preferences ---
    notes = fetch_notes(user_id)
    preferences = fetch_preferences(user_id)

    logger.info(
        f"Fetched context for {user_id}: "
        f"{len(history)} history items, {len(notes)} notes, {len(preferences)} preferences"
    )

    return {
        "fetched_history": history,
        "fetched_notes": notes,
        "fetched_preferences": preferences,
    }


def aggregate_patterns_node(state: InsightsState) -> dict:
    """Summarize behavioral patterns from history metadata using Bedrock."""
    history = state.get("fetched_history") or []

    if not history:
        return {"aggregated_patterns": "No history available to analyze."}

    # Build a compact summary of metadata across all history items
    metadata_entries = []
    for item in history:
        text = item.get("text", "")[:80]
        meta = item.get("metadata") or {}
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except (json.JSONDecodeError, TypeError):
                meta = {}

        mood = meta.get("mood")
        day = meta.get("day_of_week")
        time = meta.get("time_of_day")
        season = meta.get("season")
        status = meta.get("calendar_status")

        parts = [f'"{text}"']
        if mood:
            parts.append(f"mood={mood}")
        if day:
            parts.append(f"day={day}")
        if time:
            parts.append(f"time={time}")
        if season:
            parts.append(f"season={season}")
        if status:
            parts.append(f"calendar={status}")

        metadata_entries.append(" | ".join(parts))

    history_block = "\n".join(metadata_entries[:50])

    prompt = (
        "You are a behavioral analyst. Below is a user's activity history "
        "from the last 30 days with extracted metadata.\n\n"
        f"--- HISTORY ---\n{history_block}\n--- END ---\n\n"
        "Identify recurring behavioral patterns. Focus on:\n"
        "1. Mood trends by day of week or time of day\n"
        "2. Productivity patterns (busy vs free periods)\n"
        "3. Seasonal or temporal habits\n"
        "4. Any consistent routines\n\n"
        "Write a concise summary (3-5 bullet points) of the patterns you observe. "
        "If the data is sparse, note that and summarize what is available."
    )

    try:
        bedrock = BedrockService()
        response = bedrock.generate_text(
            prompt=prompt,
            model_id=BedrockModels.CLAUDE_3_5_HAIKU.model_id,
            max_tokens=512,
            temperature=0.2,
        )
        patterns = response.get("text", "").strip()
        logger.info(f"Aggregated patterns: {patterns[:120]}...")
        return {"aggregated_patterns": patterns}

    except Exception as e:
        logger.error(f"Pattern aggregation failed: {e}")
        return {"aggregated_patterns": "Pattern analysis unavailable."}


def generate_insight_node(state: InsightsState) -> dict:
    """Use Bedrock to find conflicts or opportunities between behavior and preferences."""
    patterns = state.get("aggregated_patterns") or ""
    notes = state.get("fetched_notes") or []
    preferences = state.get("fetched_preferences") or []

    # Format notes
    notes_block = "\n".join(
        f'- "{n.get("content", "")}"' for n in notes[:20]
    ) or "(No notes)"

    # Format preferences
    prefs_block = "\n".join(
        f"- {p.get('category', '?')}/{p.get('key', '?')}: {p.get('value', '?')}"
        for p in preferences[:20]
    ) or "(No preferences)"

    prompt = (
        "You are a proactive personal assistant. Your job is to find conflicts "
        "or opportunities between a user's actual behavior and their stated preferences.\n\n"
        f"--- BEHAVIORAL PATTERNS ---\n{patterns}\n\n"
        f"--- USER NOTES ---\n{notes_block}\n\n"
        f"--- STATED PREFERENCES ---\n{prefs_block}\n\n"
        "Analyze the above and identify:\n"
        "1. Conflicts: Where behavior contradicts preferences (e.g., user says "
        "'avoid heavy work on Mondays' but history shows deep work sessions on Mondays).\n"
        "2. Opportunities: Where behavior aligns with preferences and can be reinforced, "
        "or where a small change would improve alignment.\n\n"
        "Provide a brief insight (2-4 sentences) that is specific, actionable, "
        "and grounded in the data above. Do not be generic."
    )

    try:
        bedrock = BedrockService()
        response = bedrock.generate_text(
            prompt=prompt,
            model_id=BedrockModels.CLAUDE_3_5_HAIKU.model_id,
            max_tokens=512,
            temperature=0.3,
        )
        insight = response.get("text", "").strip()
        logger.info(f"Generated insight: {insight[:120]}...")
        return {"generated_insight": insight}

    except Exception as e:
        logger.error(f"Insight generation failed: {e}")
        return {"generated_insight": "Unable to generate insight at this time."}


def formulate_action_node(state: InsightsState) -> dict:
    """Turn the insight into a concrete, schedulable action."""
    insight = state.get("generated_insight") or ""

    prompt = (
        "You are a task planner. Based on the following insight about a user's "
        "behavior and preferences, formulate ONE specific, actionable task.\n\n"
        f"Insight: {insight}\n\n"
        "Requirements for the task:\n"
        "- Must be concrete and schedulable (e.g., 'Schedule X for Y time')\n"
        "- Include a suggested day/time if the insight implies one\n"
        "- Keep it to a single sentence\n"
        "- Make it feel helpful, not prescriptive\n\n"
        "Respond with ONLY the task description, nothing else."
    )

    try:
        bedrock = BedrockService()
        response = bedrock.generate_text(
            prompt=prompt,
            model_id=BedrockModels.CLAUDE_3_5_HAIKU.model_id,
            max_tokens=256,
            temperature=0.3,
        )
        action = response.get("text", "").strip()
        logger.info(f"Suggested action: {action}")
        return {"suggested_action": action}

    except Exception as e:
        logger.error(f"Action formulation failed: {e}")
        return {"suggested_action": "Unable to formulate action at this time."}


# ---------------------------------------------------------------------------
# Graph Construction
# ---------------------------------------------------------------------------

def create_insights_graph():
    """Build the Proactive Insights graph.

    Flow: fetch_context → aggregate_patterns → generate_insight → formulate_action
    """
    workflow = StateGraph(InsightsState)

    workflow.add_node("fetch_context", fetch_context_node)
    workflow.add_node("aggregate_patterns", aggregate_patterns_node)
    workflow.add_node("generate_insight", generate_insight_node)
    workflow.add_node("formulate_action", formulate_action_node)

    workflow.set_entry_point("fetch_context")
    workflow.add_edge("fetch_context", "aggregate_patterns")
    workflow.add_edge("aggregate_patterns", "generate_insight")
    workflow.add_edge("generate_insight", "formulate_action")
    workflow.add_edge("formulate_action", END)

    return workflow.compile()


insights_app = create_insights_graph()
