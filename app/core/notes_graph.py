import os
import json
import logging
from typing import TypedDict, List

# LangGraph imports
from langgraph.graph import StateGraph, END, START

# Project imports
from app.services.mcp.tools import create_note, create_preference
from app.utils.config import get_embedder, get_llm_reasoner

# Configure logger
logger = logging.getLogger(__name__)

# --- Graph State ---
class NoteState(TypedDict):
    user_id: str
    content: str
    extracted_preferences: List[dict]
    embedding: List[float] # Add embedding to state

# --- LLM Helper ---
def get_llm_instance():
    mode = os.getenv("STROWGER_LLM_MODE", "mock")
    provider = os.getenv("STROWGER_LLM_PROVIDER", "anthropic") if mode == "real" else None

    if mode == "real":
        if provider == "anthropic":
            try:
                from anthropic import Anthropic
                return Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
            except ImportError:
                pass
        elif provider == "openai":
            try:
                from openai import OpenAI
                return OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
            except ImportError:
                pass
    return MockLLM()

class MockLLM:
    def generate(self, prompt: str, **kwargs) -> str:
        return '[{"category": "general", "key": "test_mode", "value": "active"}]'

# --- Nodes ---

def generate_embedding_node(state: NoteState) -> NoteState:
    """Generates an embedding for the note content."""
    embedder = get_embedder(mode=os.getenv("STROWGER_EMBEDDING_MODE", "mock"))

    text = state['content']
    vector = None

    # 1. Check for project-specific interface (embed_text)
    if hasattr(embedder, 'embed_text'):
        vector = embedder.embed_text(text)

    # 2. Check for LangChain Interface (embed_query)
    elif hasattr(embedder, 'embed_query'):
        vector = embedder.embed_query(text)

    # 3. Check for standard SentenceTransformer interface (encode)
    elif hasattr(embedder, 'encode'):
        vector = embedder.encode(text)

    # 4. Check for generic/custom interface (embed)
    elif hasattr(embedder, 'embed'):
        vector = embedder.embed(text)

    else:
        # Fallback if object is callable
        try:
            vector = embedder(text)
        except Exception as e:
            raise AttributeError(f"Embedder {type(embedder).__name__} has no compatible method (.embed_text, .embed_query, .encode, or .embed).")

    # Convert numpy array to Python list if necessary
    if hasattr(vector, 'tolist'):
        vector = vector.tolist()

    logger.info(f"Generated embedding of dimension {len(vector)}")
    return {"embedding": vector}

def extract_preferences_node(state: NoteState) -> NoteState:
    """Uses LLM to parse the note and extract structured preferences."""
    llm = get_llm_instance()
    prompt = f"""
    Analyze the following user note and extract explicit preferences, constraints, or goals.
    Note: "{state['content']}"
    Return a valid JSON array of objects with keys: category, key, value.
    Example: [{{"category": "fitness", "key": "workout_time", "value": "evening"}}]
    If no preferences, return [].
    """

    try:
        response_text = ""
        if hasattr(llm, 'messages'): # Anthropic
            msg = llm.messages.create(model="claude-3-5-sonnet-20241022" if os.getenv("STROWGER_LLM_MODE") == "real" else "mock", max_tokens=1024, messages=[{"role": "user", "content": prompt}])
            response_text = msg.content[0].text
        elif hasattr(llm, 'chat'): # OpenAI
            response = llm.chat.completions.create(model="gpt-4" if os.getenv("STROWGER_LLM_MODE") == "real" else "mock", messages=[{"role": "user", "content": prompt}])
            response_text = response.choices[0].message.content
        else:
            response_text = llm.generate(prompt)

        # Clean and parse JSON
        cleaned = response_text.strip()
        if cleaned.startswith("```json"): cleaned = cleaned[7:]
        if cleaned.startswith("```"): cleaned = cleaned[3:]
        if cleaned.endswith("```"): cleaned = cleaned[:-3]
        extracted = json.loads(cleaned)
        return {"extracted_preferences": extracted if isinstance(extracted, list) else []}
    except Exception as e:
        logger.error(f"Preference extraction error: {e}")
        return {"extracted_preferences": []}

def save_to_db_node(state: NoteState) -> NoteState:
    """Saves the note, embedding, and preferences to Supabase."""
    try:
        # Create note with embedding
        note_id = create_note(
            user_id=state['user_id'],
            content=state['content'],
            embedding=state['embedding'] # Pass embedding
        )
        logger.info(f"Saved note {note_id} with embedding")

        # Save Preferences
        for pref in state['extracted_preferences']:
            create_preference(
                user_id=state['user_id'],
                category=pref.get('category'),
                key=pref.get('key'),
                value=pref.get('value'),
                source_note_id=note_id
            )
    except Exception as e:
        logger.error(f"DB Save error: {e}")
    
    return state

# --- Graph Construction ---
def create_notes_graph():
    workflow = StateGraph(NoteState)
    workflow.add_node("generate_embedding", generate_embedding_node)
    workflow.add_node("extract_preferences", extract_preferences_node)
    workflow.add_node("save_to_db", save_to_db_node)
    
    # New Flow: Generate -> Extract -> Save
    workflow.set_entry_point("generate_embedding")
    workflow.add_edge("generate_embedding", "extract_preferences")
    workflow.add_edge("extract_preferences", "save_to_db")
    workflow.add_edge("save_to_db", END)
    
    return workflow.compile()

notes_app = create_notes_graph()