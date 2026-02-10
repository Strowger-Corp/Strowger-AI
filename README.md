# Strowger AI - Notes-Driven Personalization & Insights

An intelligent AI assistant with **Notes-Driven Personalization** that learns from your notes to provide personalized recommendations and insights.

## 🌟 Features

### Notes-Driven Personalization
- **Smart Note Processing**: Automatically processes your notes using LangGraph workflows
- **Semantic Embeddings**: Understands context using all-MiniLM-L6-v2 embeddings (384 dimensions)
- **Preference Extraction**: Uses LLM to extract user preferences from natural language notes
- **Unified Memory**: Merges user history and notes into a unified memory for better recommendations
- **Preference Bias**: Applies learned preferences to boost recommendation scores
- **Vector Search**: Fast semantic search using pgvector (Supabase) or ChromaDB (local)

### Dual Mode Operation
- **Mock Mode**: Instant development with no external dependencies
- **Real Mode**: Production-ready with Supabase, Anthropic Claude, and real embeddings

### Architecture
- **LangGraph Workflows**: Advanced graph-based orchestration for notes processing
- **RAG Pipeline**: Retrieval-Augmented Generation for context-aware recommendations
- **FastAPI Backend**: RESTful API with WebSocket support
- **MCP Integration**: Model Context Protocol for tool registry

## 🚀 Quick Start

### 1. Installation

```bash
# Clone the repository
git clone https://gitlab.com/youssefjeannot2026-group/strowger-ai.git
cd strowger-ai

# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install poetry
poetry install
```

### 2. Configuration

```bash
# Copy environment template
cp .env.example .env

# Edit .env with your preferred mode
nano .env
```

**For Development (Mock Mode - No API keys needed):**
```env
STROWGER_MODE_PRESET=mock
```

**For Production (Real Mode - Requires API keys):**
```env
STROWGER_MODE_PRESET=real
SUPABASE_URL=https://yourproject.supabase.co
SUPABASE_ANON_KEY=your_supabase_anon_key
ANTHROPIC_API_KEY=sk-ant-your_key_here
```

**For Testing Embeddings Locally:**
```env
STROWGER_MODE_PRESET=semantic-dev
```

### 3. Database Setup (Real Mode Only)

```bash
# Run SQL migrations in Supabase SQL Editor
# Execute: db/20260206_add_notes_and_preferences.sql
```

This creates:
- `user_notes` table with pgvector embeddings (384 dimensions)
- `user_preferences` table with extracted preferences
- Optimized indexes for fast vector search

### 4. Run the Application

```bash
# Start the FastAPI server
uvicorn app.main:app --reload

# Or use the main entry point
python app/main.py
```

## 📚 Usage Examples

### Creating Notes (API)

```python
import requests

# Create a note - automatically extracts preferences and generates embeddings
response = requests.post("http://localhost:8000/notes", json={
    "user_id": "user_123",
    "content": "I really enjoy doing my workout in the evening after 6pm."
})

# Response includes extracted preferences
# {
#   "status": "success",
#   "extracted_preferences": [
#     {"category": "fitness", "key": "workout_time", "value": "evening"}
#   ]
# }
```

### Getting Recommendations

```python
# Get personalized recommendations based on notes and history
response = requests.post("http://localhost:8000/recommend", json={
    "query": "Recommend a fitness session for 7 PM",
    "user_id": "user_123",
    "top_k": 5,
    "use_embeddings": True,
    "use_reasoning": False
})

# Returns semantically matched items
# Score: 0.8158 | "I really enjoy doing my workout in the evening after 6pm"
```

### Using the Notes Graph Programmatically

```python
from app.core.notes_graph import notes_app

# Process a note through the LangGraph workflow
state = notes_app.invoke({
    "user_id": "user_123",
    "content": "I prefer morning coffee meetings before 10am",
    "extracted_preferences": []
})

# Workflow automatically:
# 1. Generates embedding (384-dim vector)
# 2. Extracts preferences using LLM
# 3. Saves to database
```

## 🧪 Testing

```bash
# Run the semantic search test
python3 tests/test_embeddings.py

# Expected output:
# ✅ Note saved with embedding (dim: 384)
# ✅ SUCCESS: The system semantically matched '7 PM' to 'Evening after 6pm'!
```

## 🏗️ Architecture

### LangGraph Workflow (notes_graph.py)
```
User Note → Generate Embedding → Extract Preferences → Save to DB
```

### Orchestrator Flow (orchestrator.py)
```
Query → Fetch History → Fetch Notes → Merge Memory →
Get Recommendations → Apply Preference Bias → Return Results
```

### Key Components

| Component | Mock Mode | Real Mode |
|-----------|-----------|-----------|
| **Embeddings** | MockEmbedder (deterministic hash) | RealEmbedder (all-MiniLM-L6-v2) |
| **Vector Store** | In-memory dict | ChromaDB or Supabase pgvector |
| **LLM** | MockLLM (fake responses) | Anthropic Claude or OpenAI GPT |
| **Database** | JSON in-memory | Supabase PostgreSQL |

## 📁 Project Structure

```
strowger-ai/
├── app/
│   ├── api/
│   │   ├── routes.py          # FastAPI endpoints (/notes, /recommend)
│   │   └── websocket.py       # WebSocket support
│   ├── core/
│   │   ├── orchestrator.py    # Main workflow orchestration
│   │   ├── notes_graph.py     # LangGraph notes processing
│   │   ├── recommender.py     # Recommendation engine
│   │   └── rag.py             # RAG pipeline
│   ├── services/
│   │   ├── mcp/
│   │   │   └── tools.py       # MCP tools (notes, preferences)
│   │   └── embeddings.py      # Embedding & vector store
│   └── utils/
│       └── config.py          # Configuration factory
├── db/
│   └── 20260206_add_notes_and_preferences.sql  # Database schema
├── tests/
│   └── test_embeddings.py     # Semantic search test
├── .env.example               # Configuration template
├── pyproject.toml             # Poetry dependencies
└── README.md                  # This file
```

## 🔧 Configuration Modes

### STROWGER_MODE_PRESET Options

| Mode | Use Case | Dependencies | API Keys |
|------|----------|--------------|----------|
| **mock** | Fast development | None | Not required |
| **semantic-dev** | Test embeddings locally | sentence-transformers (~33MB) | Not required |
| **real** | Production | Supabase, sentence-transformers, anthropic | Required |

### Advanced: Individual Mode Configuration

For fine-grained control, override individual services:

```env
# Don't use preset
STROWGER_MODE=mock              # Data source
STROWGER_LLM_MODE=real          # Use real LLM
STROWGER_EMBEDDING_MODE=real    # Use real embeddings
STROWGER_VECTOR_STORE=chroma    # Use local ChromaDB
ANTHROPIC_API_KEY=sk-ant-...    # Only needed for LLM
```

## 🔬 How It Works

### 1. Note Processing Pipeline
```python
# When you create a note, the LangGraph workflow runs:

# Step 1: Generate Embedding
embedding = embedder.embed_text("I enjoy evening workouts")
# → [0.234, -0.156, 0.789, ...] (384 dimensions)

# Step 2: Extract Preferences
llm_response = llm.analyze("I enjoy evening workouts")
# → [{"category": "fitness", "key": "time", "value": "evening"}]

# Step 3: Save to Database
save_note(content, embedding)
save_preferences(extracted_preferences)
```

### 2. Semantic Search
```python
# When you query for recommendations:

# Step 1: Embed the query
query_vector = embedder.embed_text("fitness session at 7 PM")

# Step 2: Vector similarity search
results = vector_store.search(query_vector, top_k=5)
# → Finds notes with similar embeddings (cosine similarity)

# Step 3: Apply preference bias
boosted_results = apply_preference_bias(results, user_preferences)
# → Increases scores for items matching user's preferences
```

## 🛠️ API Endpoints

### Health Check
```bash
GET /health
```

Response:
```json
{
  "status": "ok",
  "mode": "mock",
  "langgraph_available": true,
  "config": {
    "mode": "mock",
    "llm_mode": "mock",
    "embedding_mode": "real",
    "vector_store": "mock"
  }
}
```

### Create Note
```bash
POST /notes
Content-Type: application/json

{
  "user_id": "user_123",
  "content": "I prefer morning coffee meetings before 10am"
}
```

### Get Recommendations
```bash
POST /recommend
Content-Type: application/json

{
  "query": "Schedule a coffee chat",
  "user_id": "user_123",
  "top_k": 5,
  "use_embeddings": true,
  "use_reasoning": false
}
```

## 📊 Performance

- **Mock Mode**: Instant responses (< 10ms)
- **Real Mode with Embeddings**: ~100-200ms per query
- **Vector Search**: < 50ms for 10k+ documents (with pgvector indexes)
- **LLM Reasoning**: +1-3s per recommendation (optional)

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📝 License

This project is proprietary software developed by Strowger.

## 👥 Authors

- **Rayen Khadraoui** - *Initial work* - rayen.khadraoui@strowger.fr

## 🙏 Acknowledgments

- LangGraph for workflow orchestration
- sentence-transformers for semantic embeddings
- Anthropic for Claude LLM
- Supabase for backend infrastructure

---

**Ready to deploy?** Check that:
- [ ] .env is configured with proper API keys
- [ ] Database migrations are executed (Real mode)
- [ ] Dependencies are installed (`poetry install`)
- [ ] Tests pass (`python3 tests/test_embeddings.py`)
