# Phase 4a — Vector Search Runbook

## Objective

Enable semantic search over `PerformanceReview.review_text` using Amazon Bedrock
embeddings and a Neo4j native vector index (Phase 4a of the HR Analytics spec).

## Prerequisites

- Neo4j 5.x reachable (`NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`)
- Silver `dimensions/performance_review` present (Phase 2)
- AWS credentials / SSO with Bedrock access in `us-west-2`
- Bedrock model access for `amazon.titan-embed-text-v2:0`

```powershell
$env:NEO4J_URI="bolt://localhost:7687"
$env:NEO4J_USER="neo4j"
$env:NEO4J_PASSWORD="change-me-local"
$env:AWS_REGION="us-west-2"
$env:AWS_PROFILE="Gen-AI-Dev-Team-061051234909"   # if using SSO
# aws sso login --profile Gen-AI-Dev-Team-061051234909
```

Optional env:

| Variable | Default | Purpose |
|----------|---------|---------|
| `BEDROCK_EMBEDDING_MODEL_ID` | `amazon.titan-embed-text-v2:0` | Embedding model |
| `BEDROCK_EMBEDDING_DIMENSIONS` | `1024` | 256 / 512 / 1024 |
| `PHASE4A_VECTOR_INDEX` | `performance_review_embedding` | Index name |
| `PHASE4A_EMBED_BATCH_SIZE` | `32` | Reviews per Bedrock batch |

## One-shot setup (pilot)

```powershell
cd hr_project/HR
pip install -r requirements-gold.txt
pip install -e .

# Load reviews from Silver → Neo4j, embed, create vector index
python -m phase4a.run_embed --config phase2/config/pilot.yaml

# Smoke search
python -m phase4a.run_embed --skip-load --skip-embed --smoke-query "strong leadership and mentoring"
python -m phase4a.status
```

Step-by-step:

```powershell
python -m phase4a.load_reviews --config phase2/config/pilot.yaml
python -m phase4a.embed_reviews
python -m phase4a.create_index
python -m phase4a.status
```

## Acceptance check

1. Pick a known `review_text` from Neo4j.
2. Paraphrase it as the query.
3. Confirm that `review_id` appears in the top 3 hits from:

```powershell
python -c "from phase4a.search import search_similar_reviews; print(search_similar_reviews('YOUR PARAPHRASE', top_k=3))"
```

`is_search_ready()` is true only when **at least one review has an embedding** and the vector index state is **ONLINE** (not merely that the index name exists).

Phase 5 Reviews UI uses `POST /api/reviews/search` once `tier2_available` and
`is_search_ready()` are true.

## Pilot path (single path — prefer this)

```powershell
# Tier 1 Gold must already be in Neo4j
python -m phase4a.load_tier2 --config phase2/config/pilot.yaml   # if reviews/skills not loaded
python -m phase4a.run_embed --config phase2/config/pilot.yaml
python -m phase4a.status
# Health: reviews_search_available should become true
```

Do **not** claim Reviews search works until `python -m phase4a.status` shows embeddings + ONLINE index.

## Phase 4b (GraphRAG)

GraphRAG Text2Cypher lives in `phase3/graphrag/` and is also importable as
`phase4b` (re-export). See [../phase3/docs/graphrag_runbook.md](../phase3/docs/graphrag_runbook.md).

## Cost / ops notes

- Pilot (~4–5K reviews × Titan V2): usually seconds–minutes and low Bedrock cost.
- Full corpus (~150–200K reviews): embed in batches; prefer EC2/IAM role; record
  wall-clock and approximate token spend in this runbook after the first full run.
- Rebuild: `python -m phase4a.embed_reviews --force` then ensure index is ONLINE.
