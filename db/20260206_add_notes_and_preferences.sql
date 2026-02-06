-- 1. Enable pgvector extension
create extension if not exists vector;

-- 2. Add embedding column (all-MiniLM-L6-v2 produces 384 dimensions)
ALTER TABLE user_notes 
ADD COLUMN IF NOT EXISTS embedding vector(384);

-- 3. Create an index for fast vector search
CREATE INDEX IF NOT EXISTS idx_user_notes_embedding 
ON user_notes 
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);

-- 4. Create table for user notes
CREATE TABLE IF NOT EXISTS user_notes (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  user_id UUID NOT NULL,
  content TEXT NOT NULL,
  metadata JSONB DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);

-- 5. Create table for extracted preferences
CREATE TABLE IF NOT EXISTS user_preferences (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  user_id UUID NOT NULL,
  category TEXT NOT NULL,
  key TEXT NOT NULL,
  value JSONB NOT NULL,
  confidence FLOAT DEFAULT 1.0,
  source_note_id UUID REFERENCES user_notes(id) ON DELETE CASCADE,
  updated_at TIMESTAMPTZ DEFAULT now(),
  UNIQUE(user_id, category, key) -- Prevent duplicates
);

-- 6. Add Indexes for performance
CREATE INDEX IF NOT EXISTS idx_user_notes_user_id ON user_notes(user_id);
CREATE INDEX IF NOT EXISTS idx_user_preferences_user_id ON user_preferences(user_id);
CREATE INDEX IF NOT EXISTS idx_user_preferences_source ON user_preferences(source_note_id);


