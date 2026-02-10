import os
import sys
sys.path.insert(0, os.getcwd())

# Configuration
os.environ["STROWGER_MODE"] = "mock"
os.environ["STROWGER_EMBEDDING_MODE"] = "real" # Force real embeddings

from app.services.mcp.tools import fetch_notes, MOCK_NOTES_DB
from app.core.notes_graph import notes_app
from app.core.orchestrator import run_workflow

def test_semantic_search():
    user_id = "test_user_embeddings"
    
    # Clear previous data for this user
    MOCK_NOTES_DB.clear()
    
    # 1. Use the GRAPH to create the note (Triggers Embedding Generation)
    content = "I really enjoy doing my workout in the evening after 6pm."
    print(f"1. Processing note via Notes Graph: '{content}'...")
    
    state_input = {
        "user_id": user_id,
        "content": content,
        "extracted_preferences": []
    }
    
    # This runs: Embedding Node -> Extraction -> Save
    notes_app.invoke(state_input)
    
    # 2. Verify the note now has an embedding (Check the Mock DB)
    notes = fetch_notes(user_id)
    if notes:
        emb = notes[0].get('embedding')
        if emb:
            print(f"   ✅ Note saved with embedding (dim: {len(emb)})")
        else:
            print("   ❌ Error: Note saved WITHOUT embedding.")
            return
    else:
        print("   ❌ Error: Note not found in DB.")
        return

    # 3. Perform Semantic Search
    # "Fitness session at 7 PM" should match "Evening workout after 6pm"
    query = "Recommend a fitness session for 7 PM"
    
    print(f"\n2. Searching semantically for: '{query}'...")
    results = run_workflow(
        context=query,
        top_k=3,
        mode="mock",
        user_id=user_id,
        enable_embeddings=True, # Use vector store
        enable_reasoning=False
    )
    
    print("\nResults:")
    found_match = False
    for i, r in enumerate(results):
        print(f"{i+1}. Score: {r['_score']:.4f} | Text: {r['text'][:70]}...")
        
        # Check if we retrieved our specific note
        if r.get('type') == 'note' and 'evening' in r['text'].lower():
            found_match = True
            print("      ^^^ Found our Evening Note ^^^")
            
    if found_match:
        print("\n✅ SUCCESS: The system semantically matched '7 PM' to 'Evening after 6pm'!")
    else:
        print("\n⚠️ No match found. Check if the Vector Store is reading the 'embedding' field from unified memory.")

if __name__ == "__main__":
    test_semantic_search()