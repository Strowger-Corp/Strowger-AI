-- Migration: Add metadata JSONB column to user_history for enriched embeddings
-- Date: 2026-02-12
-- Purpose: Store extracted features (mood, day_of_week, time_of_day, season,
--          calendar_status) alongside original text to support the
--          "Enriched Embedding" pattern.

-- Add metadata JSONB column to store extracted features
ALTER TABLE user_history
ADD COLUMN IF NOT EXISTS metadata JSONB DEFAULT '{}'::jsonb;

-- Create GIN index for fast filtering by features (e.g., mood)
CREATE INDEX IF NOT EXISTS idx_history_metadata_gin
ON user_history USING GIN (metadata);
