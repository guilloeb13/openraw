-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Create indexes will be handled by SQLAlchemy models
-- This script just ensures the extension is enabled
