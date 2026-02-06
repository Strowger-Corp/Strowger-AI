import requests
import json

BASE_URL = "http://localhost:8000" 

def run_test():
    user_id = "test_user_123"
    
    # 1. Create a Note
    note_payload = {
        "user_id": user_id,
        "content": "I've decided to start going to the gym in the evening. I prefer weight training over cardio.",
        "metadata": {"source": "test"}
    }
    
    print("1. Creating note...")
    resp = requests.post(f"{BASE_URL}/notes", json=note_payload)
    print("Response:", resp.json())
    
    # 2. Ask for Recommendations
    rec_payload = {
        "query": "What should I do for my workout?",
        "user_id": user_id,
        "top_k": 2,
        "use_reasoning": False
    }
    
    print("\n2. Getting recommendations...")
    rec_resp = requests.post(f"{BASE_URL}/recommend", json=rec_payload)
    results = rec_resp.json()
    
    print(f"Query: {results['query']}")
    for i, res in enumerate(results['results']):
        print(f"Rank {i+1}: {res['text']} (Score: {res['score']})")
    
    # 3. Verify that the "Evening" note appeared in recommendations
    # (It might take a moment for the LLM to extract the preference and score it)

if __name__ == "__main__":
    run_test()