# 🚀 Strowger AI - Quick Start Guide

## TL;DR - Get Started in 30 Seconds

### Dev Mode (No Setup Required)
```bash
# Terminal 1: Start the server
uvicorn app.api.app:app --reload

# Terminal 2: Test it
curl http://localhost:8000/health
curl -X POST http://localhost:8000/recommend \
  -H "Content-Type: application/json" \
  -d '{"query": "Python tutorial"}'

# Or open browser and go to:
# http://localhost:8000/docs
```

### Switch to Production (5 Minutes Setup)
```bash
# 1. Get Supabase credentials from https://supabase.com
# 2. Get LLM API key (OpenAI, Anthropic, or Google)
# 3. Update .env:
STROWGER_MODE_PRESET=real
SUPABASE_URL=your_url
SUPABASE_ANON_KEY=your_key
ANTHROPIC_API_KEY=your_key

# 4. Run (same command!)
uvicorn app.api.app:app --reload
```

---

## Detailed Setup

### Option 1: DEV MODE (Recommended to Start)
**No API keys, no database, instant startup**

```bash
# 1. Activate environment
cd /home/poste3/Strowger\ Github/Strowger-AI
source .venv/bin/activate

# 2. Ensure .env exists (default is already mock)
cp .env.example .env  # If not exists

# 3. Run the server
uvicorn app.api.app:app --reload
```

Expected output:
```
🚀 Strowger AI Server Starting
   Mode: mock
   LLM: mock
   Embeddings: mock
   Vector Store: mock
   URL: http://localhost:8000
   Docs: http://localhost:8000/docs
```

✅ **Server is ready at http://localhost:8000/docs**

---

### Option 2: PRODUCTION MODE (Full Power)

#### Step 1: Set Up Supabase (Database)
```bash
# 1. Go to https://supabase.com
# 2. Create free account
# 3. Create new project
# 4. Copy these from Project Settings:
#    - URL: https://xxxxx.supabase.co
#    - Anon Key: eyJxxx...
```

#### Step 2: Set Up LLM API (Optional but Recommended)
**Choose ONE provider:**

**Option A: Anthropic (Claude)**
```bash
# Go to: https://console.anthropic.com/
# Create API key: sk-ant-...
# Add to .env: ANTHROPIC_API_KEY=sk-ant-...
```

**Option B: OpenAI (ChatGPT)**
```bash
# Go to: https://platform.openai.com/api-keys
# Create API key: sk-...
# Add to .env: OPENAI_API_KEY=sk-...
```

**Option C: Google (Gemini)**
```bash
# Go to: https://aistudio.google.com/app/apikey
# Create API key
# Add to .env: GOOGLE_API_KEY=...
```

#### Step 3: Update .env
```bash
# Edit .env file:

# Quick switch (recommended):
STROWGER_MODE_PRESET=real

# OR fine-grained control:
STROWGER_MODE=real
STROWGER_LLM_MODE=real
STROWGER_EMBEDDING_MODE=real
STROWGER_VECTOR_STORE=chroma

# Supabase credentials:
SUPABASE_URL=https://xxxxx.supabase.co
SUPABASE_ANON_KEY=eyJxxx...

# LLM API key (choose one):
ANTHROPIC_API_KEY=sk-ant-...
# OR
OPENAI_API_KEY=sk-...
# OR
GOOGLE_API_KEY=...
```

#### Step 4: Start Server
```bash
# Exact same command!
uvicorn app.api.app:app --reload
```

✅ **Server is now using real embeddings + LLM APIs**

---

## How to Run

### Method 1: FastAPI Server (Recommended)
```bash
# Development (auto-reload)
uvicorn app.api.app:app --reload

# Production (multiple workers)
uvicorn app.api.app:app --workers 4 --port 8000

# Custom port
uvicorn app.api.app:app --port 3000 --reload

# Full options
uvicorn app.api.app:app \
  --host 0.0.0.0 \
  --port 8000 \
  --reload \
  --env-file .env
```

### Method 2: CLI (Quick Test)
```bash
# Simple test
python main.py

# Custom query
STROWGER_INTENT="Machine learning tutorial" python main.py

# Custom mode
STROWGER_MODE=real python main.py
```

### Method 3: Python Script (Programmatic)
```python
from app.core.orchestrator import run_workflow

results = run_workflow(
    context="Python tutorial",
    top_k=5,
    mode="real",
    enable_embeddings=True,
    enable_reasoning=True,
)

for rec in results:
    print(f"• {rec['text']} (score: {rec['_score']:.0%})")
```

### Method 4: Docker (Optional)
```bash
# Build image
docker build -t strowger-ai .

# Run container
docker run -p 8000:8000 \
  -e STROWGER_MODE_PRESET=real \
  -e ANTHROPIC_API_KEY=$ANTHROPIC_API_KEY \
  strowger-ai
```

---

## API Usage

### 1. Health Check
```bash
curl http://localhost:8000/health

# Response:
# {"status": "healthy", "mode": "mock"}
```

### 2. Get Recommendations
```bash
curl -X POST http://localhost:8000/recommend \
  -H "Content-Type: application/json" \
  -d '{
    "query": "I want to learn Python",
    "top_k": 5
  }'

# Response:
# {
#   "query": "I want to learn Python",
#   "results": [
#     {
#       "id": "item1",
#       "text": "Python Programming Course",
#       "score": 0.95,
#       "reasoning": null
#     },
#     ...
#   ],
#   "metadata": {"count": 5, "mode": "mock"}
# }
```

### 3. With LLM Reasoning (Slower but Smarter)
```bash
curl -X POST http://localhost:8000/recommend \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Best frameworks for machine learning",
    "top_k": 3,
    "user_id": "user123",
    "use_reasoning": true
  }'

# Returns explanations for each recommendation
```

### 4. Hybrid Search
```bash
curl -X POST http://localhost:8000/recommend \
  -H "Content-Type: application/json" \
  -d '{
    "query": "deep learning pytorch",
    "retrieval_method": "hybrid",
    "use_feedback": true,
    "use_embeddings": true
  }'
```

### 5. Interactive API Docs
```
Open: http://localhost:8000/docs
(Swagger UI - test all endpoints with visual interface)
```

---

## Mode Comparison

| Feature | Dev | Production |
|---------|-----|------------|
| **Startup** | Instant | ~10s (first run) |
| **Cost** | Free | Free (real APIs) |
| **Quality** | Mock data | Real recommendations |
| **Embeddings** | Hashing | all-MiniLM-L6-v2 |
| **LLM** | Mock responses | Real Claude/ChatGPT |
| **Storage** | In-memory | Supabase |
| **Setup Time** | 0 min | 5 min |

---

## Switching Modes

### Quick Switch with STROWGER_MODE_PRESET

```bash
# Dev Mode (mock everything)
STROWGER_MODE_PRESET=mock uvicorn app.api.app:app --reload

# Production (real everything)
STROWGER_MODE_PRESET=real uvicorn app.api.app:app --reload

# Semantic Dev (real embeddings, mock LLM - for testing)
STROWGER_MODE_PRESET=semantic-dev uvicorn app.api.app:app --reload
```

### Or Edit .env
```bash
# Change this line in .env:
STROWGER_MODE_PRESET=mock    # or: real, semantic-dev

# Save and restart server
```

---

## Troubleshooting

### ❌ "Port 8000 already in use"
```bash
# Use different port
uvicorn app.api.app:app --port 8001 --reload

# Or kill the process
lsof -ti:8000 | xargs kill -9
```

### ❌ "ModuleNotFoundError"
```bash
# Reinstall dependencies
pip install -r requirements.txt
```

### ❌ "AuthenticationError" (Supabase/OpenAI)
```bash
# Check .env credentials:
cat .env | grep -i key

# Keys should:
# - Not have extra spaces
# - Start with correct prefix (sk-, eyJ-, etc.)
# - Be from correct project
```

### ❌ "Slow first run with real embeddings"
```bash
# Normal! First run downloads model (~350MB)
# This only happens once - subsequent runs are fast
# Models are cached at: ~/.cache/huggingface/hub/
```

### ❌ "Tests failing"
```bash
# Run tests first to check setup
pytest tests/ -v

# All 20 tests should pass
# If not, check Python version (need 3.12+)
python --version
```

---

## Environment Variables Reference

### Mode Configuration
```bash
STROWGER_MODE_PRESET=mock           # Preset: mock, real, semantic-dev
STROWGER_MODE=mock                  # Individual: mock, real
STROWGER_LLM_MODE=mock              # LLM: mock, real
STROWGER_EMBEDDING_MODE=mock        # Embeddings: mock, real
STROWGER_VECTOR_STORE=mock          # Storage: mock, chroma, supabase
```

### API Keys (Production)
```bash
SUPABASE_URL=https://xxxx.supabase.co
SUPABASE_ANON_KEY=eyJxxx...
ANTHROPIC_API_KEY=sk-ant-xxx
OPENAI_API_KEY=sk-xxx
GOOGLE_API_KEY=xxx
```

### Server Configuration
```bash
HOST=0.0.0.0                # Server host
PORT=8000                   # Server port
CORS_ORIGINS=*              # CORS origins
```

---

## Architecture Quick View

```
Request
   ↓
[Input Processing]
   ↓
[Retrieval]
   ├─ Dense (embeddings-based)
   ├─ Sparse (token-based)
   └─ Hybrid (combined)
   ↓
[Ranking]
   ├─ Relevance (semantic similarity)
   ├─ Recency (time-based decay)
   └─ Feedback (user preferences)
   ↓
[LLM Reasoning] (Optional)
   ├─ Generate explanations
   └─ Context synthesis
   ↓
Response + Metadata
```

---

## Next Steps

1. **Start in Dev Mode**: `uvicorn app.api.app:app --reload`
2. **Test API**: Open http://localhost:8000/docs
3. **Try Queries**: Use the Swagger UI to test endpoints
4. **Switch to Prod**: Update .env and restart server
5. **Monitor Results**: Check recommendations quality
6. **Add Feedback**: Submit feedback to improve rankings

---

## Files Needed

- ✅ `.env` - Configuration (copy from `.env.example`)
- ✅ `.venv/` - Python virtual environment
- ✅ `app/` - Application code
- ✅ `requirements.txt` - Dependencies

---

## Support

If something isn't working:

1. Check logs: Look at terminal output
2. Run tests: `pytest tests/ -v`
3. Check config: `python -c "from app.utils.config import get_config; print(get_config())"`
4. Review `.env`: Make sure credentials are correct
5. Check Python: `python --version` (need 3.12+)

---

**Ready? Start the server:**
```bash
uvicorn app.api.app:app --reload
```

**Then open:**
```
http://localhost:8000/docs
```

Enjoy! 🎉
