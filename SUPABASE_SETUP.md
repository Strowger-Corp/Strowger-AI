# Supabase Setup Guide - pgvector Integration

This guide walks you through setting up Supabase as your backend for user history data and pgvector for semantic embeddings storage.

## Table of Contents
1. [Supabase Project Setup](#supabase-project-setup)
2. [Database Schema & pgvector](#database-schema--pgvector)
3. [Environment Configuration](#environment-configuration)
4. [Migration from Mock Data](#migration-from-mock-data)
5. [Testing the Integration](#testing-the-integration)
6. [Production Considerations](#production-considerations)

---

## Supabase Project Setup

### 1. Create a Supabase Account
- Go to [supabase.com](https://supabase.com)
- Sign up and create a new project
- Choose region closest to your users
- Set a strong password (you won't need to remember it - use API keys instead)

### 2. Get Your Credentials
After project creation, go to **Project Settings** → **API**:
- Copy your **Project URL** (example: `https://your-project.supabase.co`)
- Copy your **anon public key** (under "Project API keys")

### 3. Enable pgvector Extension
Supabase should have pgvector enabled by default. To verify:
1. Go to **SQL Editor** in the Supabase dashboard
2. Run:
```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

---

## Database Schema & pgvector

### Create Tables

Run these SQL statements in Supabase **SQL Editor**:

#### 1. User History Table
```sql
CREATE TABLE user_history (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id TEXT NOT NULL,
  text TEXT NOT NULL,
  category TEXT,
  tags TEXT[] DEFAULT '{}',
  created_at TIMESTAMP DEFAULT NOW(),
  updated_at TIMESTAMP DEFAULT NOW(),
  CONSTRAINT user_history_user_id_fkey UNIQUE(user_id, text, created_at)
);

CREATE INDEX idx_user_history_user_id ON user_history(user_id);
CREATE INDEX idx_user_history_created_at ON user_history(created_at DESC);
```

#### 2. Feedback Table
```sql
CREATE TABLE user_feedback (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id TEXT NOT NULL,
  history_id UUID NOT NULL REFERENCES user_history(id) ON DELETE CASCADE,
  action TEXT CHECK (action IN ('acted', 'ignored')),
  created_at TIMESTAMP DEFAULT NOW(),
  CONSTRAINT unique_feedback UNIQUE(user_id, history_id, action, created_at)
);

CREATE INDEX idx_user_feedback_user_id ON user_feedback(user_id);
CREATE INDEX idx_user_feedback_history_id ON user_feedback(history_id);
```

#### 3. Embeddings Table (pgvector)
```sql
CREATE TABLE embeddings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  history_id UUID NOT NULL UNIQUE REFERENCES user_history(id) ON DELETE CASCADE,
  model TEXT NOT NULL DEFAULT 'all-MiniLM-L6-v2',
  embedding vector(384),  -- 384-dim for all-MiniLM-L6-v2
  created_at TIMESTAMP DEFAULT NOW(),
  CONSTRAINT embeddings_embedding_not_null CHECK (embedding IS NOT NULL)
);

CREATE INDEX idx_embeddings_history_id ON embeddings(history_id);
CREATE INDEX idx_embeddings_model ON embeddings(model);
```

### Enable Row-Level Security (RLS)

Set up policies to ensure users can only access their own data:

```sql
-- Enable RLS on all tables
ALTER TABLE user_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE embeddings ENABLE ROW LEVEL SECURITY;

-- Policy: Users can only read/write their own history
CREATE POLICY user_history_policy ON user_history
  USING (auth.uid()::text = user_id)
  WITH CHECK (auth.uid()::text = user_id);

-- Policy: Users can only see their own feedback
CREATE POLICY user_feedback_policy ON user_feedback
  USING (auth.uid()::text = user_id)
  WITH CHECK (auth.uid()::text = user_id);

-- Policy: Users can only see embeddings for their history
CREATE POLICY embeddings_policy ON embeddings
  USING (
    history_id IN (
      SELECT id FROM user_history 
      WHERE user_id = auth.uid()::text
    )
  )
  WITH CHECK (
    history_id IN (
      SELECT id FROM user_history 
      WHERE user_id = auth.uid()::text
    )
  );
```

### Create Service Role Helper Function

For server-side operations (optional but recommended):

```sql
CREATE OR REPLACE FUNCTION add_embedding_for_history(
  p_history_id UUID,
  p_embedding vector(384),
  p_model TEXT DEFAULT 'all-MiniLM-L6-v2'
)
RETURNS void AS $$
BEGIN
  INSERT INTO embeddings (history_id, embedding, model)
  VALUES (p_history_id, p_embedding, p_model)
  ON CONFLICT (history_id) DO UPDATE SET embedding = p_embedding;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;
```

---

## Environment Configuration

### Update .env

Modify your `.env` file to use Supabase:

```bash
# ============================================================================
# QUICK MODE SELECTOR
# ============================================================================
# Comment out to use individual settings below
# STROWGER_MODE_PRESET=mock

# ============================================================================
# DATA & MCP SERVER - Supabase
# ============================================================================
STROWGER_MODE=real

# Supabase credentials (from Project Settings → API)
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your-anon-key-here

# ============================================================================
# LLM CONFIGURATION
# ============================================================================
STROWGER_LLM_MODE=real
STROWGER_LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-xxxxx

# ============================================================================
# EMBEDDINGS - Real with all-MiniLM-L6-v2
# ============================================================================
STROWGER_EMBEDDING_MODE=real
STROWGER_EMBEDDING_MODEL=all-MiniLM-L6-v2

# ============================================================================
# VECTOR STORE - Supabase pgvector
# ============================================================================
STROWGER_VECTOR_STORE=supabase
```

### Set Your User ID

For local development, add to `.env`:
```bash
# Test user ID (for local development)
STROWGER_USER_ID=test-user-001
```

---

## Migration from Mock Data

### Option 1: Import Mock Data to Supabase

Create a migration script:

```python
#!/usr/bin/env python3
import json
import os
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

# Initialize Supabase client
url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_ANON_KEY")
supabase: Client = create_client(url, key)

user_id = os.getenv("STROWGER_USER_ID", "migrated-user")

# Load mock data
with open("data/mock_history.json") as f:
    mock_data = json.load(f)

# Migrate
for item in mock_data:
    response = supabase.table("user_history").insert({
        "user_id": user_id,
        "text": item["text"],
        "category": item.get("category"),
        "tags": item.get("tags", []),
    }).execute()
    print(f"✓ Added: {item['text'][:50]}...")

print(f"\n✅ Migrated {len(mock_data)} items to Supabase")
```

Run it:
```bash
python migrate_mock_to_supabase.py
```

### Option 2: Add Data Manually

Use Supabase dashboard → **Table Editor** → `user_history` and add rows manually.

---

## Testing the Integration

### 1. Test Supabase Connection

```bash
python3 -c "
import os
from dotenv import load_dotenv
load_dotenv()

from app.utils.config import get_config
from app.services.mcp_servers import SupabaseMCPServer

config = get_config()
print('Config:', config)

mcp = SupabaseMCPServer(
    url=os.getenv('SUPABASE_URL'),
    key=os.getenv('SUPABASE_ANON_KEY'),
    user_id=os.getenv('STROWGER_USER_ID', 'test-user-001')
)

history = mcp.get_user_history()
print(f'✓ Retrieved {len(history)} items from Supabase')
for item in history[:2]:
    print(f'  - {item[\"text\"][:50]}...')
"
```

### 2. Test Recommendations with Supabase

```bash
python3 << 'EOF'
import os
from dotenv import load_dotenv
load_dotenv()

from app.core.orchestrator import run_workflow
from app.utils.config import get_config

config = get_config()
print(f"\nUsing: {config['mode']} mode with {config['embedding_mode']} embeddings")

results = run_workflow(
    context="I want to stay healthy",
    top_k=3,
    mode="real",
    enable_embeddings=True,
    embedding_mode="real",
    enable_reasoning=True,
    llm_mode="real"
)

print("\nTop Recommendations from Supabase:")
for i, rec in enumerate(results, 1):
    print(f"\n{i}. {rec['text']}")
    print(f"   Score: {rec['_score']:.1%}")
EOF
```

### 3. Test Feedback Recording

```bash
python3 << 'EOF'
import os
from dotenv import load_dotenv
load_dotenv()

from app.services.mcp_servers import SupabaseMCPServer

mcp = SupabaseMCPServer(
    url=os.getenv('SUPABASE_URL'),
    key=os.getenv('SUPABASE_ANON_KEY'),
    user_id=os.getenv('STROWGER_USER_ID')
)

# Record feedback
history = mcp.get_user_history()
if history:
    item = history[0]
    mcp.save_feedback(item['id'], 'acted')
    print(f"✓ Recorded feedback for: {item['text'][:50]}...")
EOF
```

---

## Production Considerations

### 1. Authentication & Authorization

- **For web apps**: Use Supabase Auth (GitHub, Google, email/password)
- **For mobile/API**: Use service role keys (keep secret on backend)
- **For server**: Use JWT tokens or API keys

Update `.env` for production:
```bash
# Production - service role key (keep secret, use only on backend)
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key

# Authentication method
STROWGER_AUTH_METHOD=supabase  # or "custom", "none" for dev
```

### 2. Rate Limiting

Supabase includes rate limiting. For higher throughput:
- Upgrade to paid plan
- Optimize queries (use indexes)
- Cache common recommendations

### 3. Backup Strategy

- Enable Supabase automated backups (Project Settings → Backups)
- Set backup frequency to daily or weekly
- Test restoration regularly

### 4. Monitoring

Monitor your Supabase usage:
- **Database queries**: Watch query count (affects performance)
- **Storage**: Monitor row count in tables
- **Vectors**: pgvector uses ~3KB per 384-dim embedding

### 5. Cost Optimization

- **Development**: Use free tier (unlimited queries, 500MB storage)
- **Production**: Paid plan starts at $25/month
- **Estimated for 10k users**: ~$200-400/month depending on usage

Breakdown:
- 10k users × 50 items each = 500k rows ≈ 50MB
- Embeddings: 500k × 3KB ≈ 1.5GB
- Feedback: Variable but typically 2-5x history size

---

## Troubleshooting

### "SUPABASE_URL or SUPABASE_ANON_KEY not set"
- Check `.env` file exists and has correct keys
- Run: `echo $SUPABASE_URL` to verify

### "permission denied for schema public"
- Ensure RLS policies are created correctly
- Check auth.uid() is returning a valid UUID

### "pgvector type not found"
- Enable the extension: `CREATE EXTENSION IF NOT EXISTS vector;`
- Restart your Supabase project

### Slow queries
- Add indexes (already in schema above)
- Use `EXPLAIN ANALYZE` to debug queries
- Consider denormalizing frequently-accessed data

---

## Next Steps

After Supabase is running:

1. **Migrate mock data** (optional)
2. **Test with all-MiniLM-L6-v2 embeddings**
3. **Add feedback loop** with Supabase storage
4. **Set up authentication** for multi-user support
5. **Deploy to production** (Vercel, Railway, AWS, etc.)

---

## Useful Links

- [Supabase Dashboard](https://supabase.com/dashboard)
- [Supabase Documentation](https://supabase.com/docs)
- [pgvector Documentation](https://github.com/pgvector/pgvector)
- [Supabase Python Client](https://github.com/supabase/supabase-py)
