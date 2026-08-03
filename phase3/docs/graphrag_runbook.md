# GraphRAG Runbook

## Prerequisites

- Neo4j graph loaded and validated (see [gold_runbook.md](gold_runbook.md))
- Amazon Bedrock model access in `us-west-2`
- Environment variables:

```bash
export NEO4J_URI=bolt://localhost:7687
export NEO4J_USER=neo4j
export NEO4J_PASSWORD=change-me-local   # must match Neo4j load / docker/.env
export AWS_REGION=us-west-2
export BEDROCK_MODEL_ID=us.anthropic.claude-haiku-4-5-20251001-v1:0
```

PowerShell (Windows):

```powershell
$env:NEO4J_URI="bolt://localhost:7687"
$env:NEO4J_USER="neo4j"
$env:NEO4J_PASSWORD="change-me-local"
$env:AWS_REGION="us-west-2"
$env:AWS_PROFILE="Gen-AI-Dev-Team-061051234909"
$env:BEDROCK_MODEL_ID="us.anthropic.claude-haiku-4-5-20251001-v1:0"
# aws sso login --profile Gen-AI-Dev-Team-061051234909
```

## Install

```bash
pip install -r requirements-gold.txt
pip install -e .
```

## Smoke test

```bash
python -m phase3.graphrag.schema_text
python -m phase3.graphrag.run_regression --scale pilot --tier 1 --dry-run
```

## Regression

```bash
python -m phase3.graphrag.run_regression --scale pilot --tier 1
python -m phase3.graphrag.run_regression --scale full --tier 1
```

## Pass criteria

- **M5 gate (pilot):** Tier-1-eligible pass count ≥ `max(16, 80% of Tier-1 bank)` (currently **20 of 25**)
- Tier 2 questions (bank IDs **22–24**) are excluded when running `--tier 1`
- Each response includes generated Cypher for explainability
- Generated Cypher must pass **question fidelity** checks (active vs all, job family, ORDER BY direction, year vs month) with one repair retry — see `phase3/graphrag/fidelity.py`

### Record a pilot M5 run

```powershell
$env:NEO4J_URI="bolt://localhost:7687"
$env:NEO4J_USER="neo4j"
$env:NEO4J_PASSWORD="change-me-local"
$env:AWS_REGION="us-west-2"
$env:AWS_PROFILE="Gen-AI-Dev-Team-061051234909"
$env:BEDROCK_MODEL_ID="us.anthropic.claude-haiku-4-5-20251001-v1:0"
python -m phase3.graphrag.run_regression --scale pilot --tier 1
```

#### Pilot M5 result (2026-07-20)

| Field | Value |
|-------|-------|
| Scale | pilot |
| Tier filter | `--tier 1` (Tier-1-eligible only) |
| Model | `us.anthropic.claude-haiku-4-5-20251001-v1:0` |
| Tier-1 passed | **22 / 25** |
| Pass bar | 20 (`max(16, 80% of Tier-1 bank)`) |
| Overall pass | **Yes** (`overall_pass: true`) |
| Latency | min 2.3s · avg 4.8s · max 10.3s |

Failed question IDs (3): **6**, **9**, **12** (span-of-control reporters; compensation variance by grade; top pay element).

Full JSON: `data/gold/scale=pilot/graphrag_regression_report.json` (local; gitignored with `data/`).

Unit tests (no Bedrock): `pytest tests/unit/test_graphrag_fidelity.py -q`

## Response shape

`pipeline.run_question()` returns:

```json
{
  "question": "...",
  "answer": "...",
  "cypher": "MATCH ...",
  "rows_returned": 42,
  "latency_ms": 1200
}
```
