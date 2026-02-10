import os
import sys
import unittest
import json

# Ensure the app is in the path
sys.path.insert(0, os.getcwd())

# Force Mock Mode for tests
os.environ["STROWGER_MODE"] = "mock"
os.environ["STROWGER_LLM_MODE"] = "mock"

from app.services.mcp.tools import create_note, fetch_notes, create_preference, fetch_preferences
from app.core.notes_graph import notes_app
from app.core.recommender import prepare_unified_memory, apply_preference_bias
from app.core.orchestrator import run_workflow

class TestNotesPersonalization(unittest.TestCase):
    user_id = "test_user_integration"
    
    def setUp(self):
        """Reset DB state before each test (Mock only)."""
        # In real mode, we wouldn't do this, but for mock in-memory lists:
        from app.services.mcp.tools import MOCK_NOTES_DB, MOCK_PREFS_DB
        MOCK_NOTES_DB.clear()
        MOCK_PREFS_DB.clear()

    def test_1_create_and_fetch_note(self):
        """Test basic CRUD for notes in mock mode."""
        content = "I enjoy reading sci-fi books on Sunday mornings."
        
        # Create
        result = create_note(self.user_id, content)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['content'], content)
        
        # Fetch
        notes = fetch_notes(self.user_id)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]['content'], content)
        
        print("✅ Test 1 Passed: Notes Created and Fetched successfully.")

    def test_2_notes_graph_extraction(self):
        """Test the LangGraph workflow extracting preferences."""
        # The Mock LLM is hardcoded to return a specific preference:
        # [{"category": "general", "key": "test_mode", "value": "active"}]
        
        content = "I prefer evening workouts."
        
        state = {
            "user_id": self.user_id,
            "content": content,
            "extracted_preferences": []
        }
        
        # Run the graph
        result = notes_app.invoke(state)
        
        # Verify LLM extraction happened (Mock response)
        prefs = result['extracted_preferences']
        self.assertIsInstance(prefs, list)
        # Check for the mock response value
        self.assertTrue(any(p['key'] == 'test_mode' for p in prefs), 
                        "Mock LLM did not return expected preference.")
        
        # Verify Persistence (Fetch from DB)
        db_prefs = fetch_preferences(self.user_id)
        self.assertTrue(len(db_prefs) > 0)
        
        print("✅ Test 2 Passed: Graph workflow extracted and saved preferences.")

    def test_3_unified_memory_logic(self):
        """Test that history and notes merge correctly."""
        # Setup Mock History
        history = [
            {"id": "h1", "text": "Old history item", "timestamp": "2023-01-01", "tags": []}
        ]
        
        # Setup Mock Note
        note_content = "New note about fitness."
        note_id = create_note(self.user_id, note_content)[0]['id']
        notes = fetch_notes(self.user_id)
        
        # Merge
        unified = prepare_unified_memory(history, notes)
        
        self.assertEqual(len(unified), 2)
        
        # Verify types
        h_item = next((x for x in unified if x['id'] == 'h1'), None)
        self.assertIsNotNone(h_item)
        self.assertEqual(h_item['type'], 'history')
        
        n_item = next((x for x in unified if x['id'] == note_id), None)
        self.assertIsNotNone(n_item)
        self.assertEqual(n_item['type'], 'note')
        self.assertEqual(n_item['text'], note_content)
        
        print("✅ Test 3 Passed: Unified memory merges history and notes correctly.")

    def test_4_preference_bias_logic(self):
        """Test that the scoring algorithm boosts preference matches."""
        # Setup explicit preference manually for this test
        create_preference(self.user_id, "fitness", "time", "evening")
        
        # Create mock results
        results = [
            {"id": "1", "text": "Go for a run in the morning", "_score": 0.50, "tags": []},
            {"id": "2", "text": "Gym session in the evening", "_score": 0.50, "tags": []}, # Should be boosted
            {"id": "3", "text": "Yoga class", "_score": 0.40, "tags": []}
        ]
        
        # Get preferences
        prefs = fetch_preferences(self.user_id)
        
        # Apply bias
        boosted = apply_preference_bias(results, prefs)
        
        # Check scores
        # Score 0.50 * 1.1 = 0.55
        self.assertGreater(boosted[1]['_score'], boosted[0]['_score'], 
                             "Evening preference should have boosted the evening item score.")
        
        print("✅ Test 4 Passed: Preference bias boosts relevant scores correctly.")

    def test_5_full_orchestrator_workflow(self):
        """Test the complete run_workflow function."""
        # 1. Inject a note
        create_note(self.user_id, "I love drinking espresso at 10am.")
        
        # 2. Run workflow
        # Note: use_embeddings=False to avoid needing sentence-transformers installed
        results = run_workflow(
            context="What should I drink?",
            top_k=3,
            mode="mock",
            user_id=self.user_id,
            enable_embeddings=False, # <--- IMPORTANT FOR NOW
            enable_reasoning=False
        )
        
        self.assertIsInstance(results, list)
        # Since we added a note about espresso, the mock history might be empty or mixed,
        # but we check that the function runs without error and returns structure.
        if len(results) > 0:
            self.assertIn('_score', results[0])
            # Check if the note appeared in results (it might be text-based matching)
            # In Mock mode, mock_history is usually used unless we mocked the fetch.
            # Here we verify the integration doesn't crash.
            
        print("✅ Test 5 Passed: Full orchestrator workflow executed successfully.")

if __name__ == '__main__':
    # Run tests
    print("🚀 Starting Notes Integration Tests...\n")
    unittest.main(argv=[''], exit=False)
    print("\n✨ All Tests Completed!")