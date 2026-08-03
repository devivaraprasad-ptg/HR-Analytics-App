# Phase 5 — Executive UI runbook

## Prerequisites

- Neo4j with Tier 1 Gold data (Talent / Reviews need Tier 2 + Phase 4a)
- Python 3.10+
- Node.js 18+
- Docker Desktop (only if you run **your own** Neo4j)

## Neo4j: your own vs shared team

The API reads `NEO4J_URI` / `NEO4J_USER` / `NEO4J_PASSWORD` from the environment.
`python -m phase5.start_api` loads `phase5/.env` (or repo `.env`) if present, then defaults to **local** Neo4j:

| Mode | When to use | URI |
|------|-------------|-----|
| **Your own** (recommended for solo work) | Docker on your machine + Gold import | `bolt://localhost:7687` |
| **Shared team** | Quick check against the shared graph | set URI in `.env` (e.g. `bolt://10.3.63.164:7687`) |

Empty Neo4j alone is not enough — you must import Gold CSVs (or point at a graph that already has them).

### One-time: run Neo4j on your machine

```powershell
cd hr_project/HR

# 1) Export Gold CSVs (needs Silver / pilot pipeline data)
python -m phase3.jobs.run_export_pilot --tier 1
# Optional Tier 2 (reviews / talent):
# python -m phase3.jobs.run_export_pilot --tier 2

# 2) Offline-import into Docker and start bolt://localhost:7687
# Choose your password (default hr-poc-local)
.\phase3\load\load_local_docker.ps1 -Password "change-me-local"
# macOS/Linux: bash phase3/load/load_local_docker.sh --password change-me-local

# 3) Credentials for Phase 5
copy phase5\.env.example phase5\.env
# Edit phase5\.env — set NEO4J_PASSWORD to the same value used above
```

Browser: http://localhost:7474 · Bolt: `bolt://localhost:7687`

Validate graph:

```powershell
$env:NEO4J_URI="bolt://localhost:7687"
$env:NEO4J_USER="neo4j"
$env:NEO4J_PASSWORD="change-me-local"
python -m phase3.validate_gold --config phase2/config/pilot.yaml --tier 1
```

To use the **shared** Neo4j instead, put that URI/password in `phase5/.env` (commented example is in `.env.example`).

## Backend

```bash
cd hr_project/HR
pip install -r requirements-gold.txt
pip install -r phase5/requirements.txt
pip install -e .

# Ask AI (Bedrock SSO) — login once when the session expires
aws sso login --profile Gen-AI-Dev-Team-061051234909

# Preferred launcher (loads phase5/.env, defaults to local Neo4j + Bedrock profile)
python -m phase5.start_api

# Or manually (PowerShell):
# $env:NEO4J_URI="bolt://localhost:7687"
# $env:NEO4J_USER="neo4j"
# $env:NEO4J_PASSWORD="change-me-local"
# uvicorn phase5.api.main:app --reload --port 8001
```

Health: http://localhost:8001/api/health  
Docs: http://localhost:8001/docs

`/api/health` should report `neo4j: true`. `bedrock_configured: true` is needed for free-text GraphRAG Ask AI.

## Frontend

```bash
cd phase5/web
npm install
npm run dev
```

UI: http://localhost:5173 (proxies `/api` to :8001)

## Notes

- Dashboard KPIs use fixed Cypher in `phase5/api/metrics/queries.py`.
- Ask AI: **guardrails**, then **GraphRAG only** for answers
  (`phase3/graphrag/pipeline.py` via Bedrock Text2Cypher → fidelity check → Neo4j → answer).
  Catalog/chip phrases are **suggestions only** — they do **not** use hardcoded Ask Cypher.
- Ask UI shows expandable Cypher + latency on each reply.
- GraphRAG schema text includes canonical patterns + few-shots (`phase3/graphrag/schema_text.py`).
- PII / employee dumps remain refused (`phase5/api/ask/guardrails.py`).
- **Reviews (Phase 4a):** load Tier 2 + embed via a single pilot path —
  `python -m phase4a.load_tier2` (if needed) then `python -m phase4a.run_embed`.
  Search is ready only when embeddings exist **and** the vector index is **ONLINE**.
  See [phase4a/docs/vector_runbook.md](../../phase4a/docs/vector_runbook.md).
- Do not commit `phase5/.env` (listed in `.gitignore`).
