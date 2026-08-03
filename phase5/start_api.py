"""Launch Phase 5 API against Neo4j (prefer local .env over shared defaults)."""

from __future__ import annotations

import os

import uvicorn

from phase5.env_loader import load_dotenv

# Load phase5/.env or repo .env first (existing process env wins).
load_dotenv()

# Defaults: YOUR local Neo4j. Override via .env or exported env vars.
# Shared remote (bolt://10.3.63.164:7687) is optional — set it in .env when needed.
os.environ.setdefault("NEO4J_URI", "bolt://localhost:7687")
os.environ.setdefault("NEO4J_USER", "neo4j")
os.environ.setdefault("NEO4J_PASSWORD", "hr-poc-local")

# Bedrock for GraphRAG Ask AI. Override with env if needed.
# Requires: aws sso login --profile Gen-AI-Dev-Team-061051234909
os.environ.setdefault("AWS_PROFILE", "Gen-AI-Dev-Team-061051234909")
os.environ.setdefault("AWS_DEFAULT_REGION", "us-west-2")
os.environ.setdefault("AWS_REGION", "us-west-2")
os.environ.setdefault("BEDROCK_MODEL_ID", "us.anthropic.claude-haiku-4-5-20251001-v1:0")

if __name__ == "__main__":
    uri = os.environ.get("NEO4J_URI", "")
    print(f"Phase 5 API -> Neo4j {uri} (user={os.environ.get('NEO4J_USER')})")
    port = int(os.environ.get("PHASE5_API_PORT", "8001"))
    uvicorn.run("phase5.api.main:app", host="127.0.0.1", port=port, reload=True)
