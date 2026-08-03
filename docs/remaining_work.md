# Remaining work (pilot vs full DoD)

Last updated during Phase 4/5 gap closure (GraphRAG fidelity + Reviews ONLINE readiness).

## Done in code (pilot)

| Area | Status |
|------|--------|
| Phase 1–2 pilot Bronze/Silver | Validated locally |
| Phase 3 Gold Tier 1 Neo4j | Loaded + validated; **8 multi-hop checks** in `validate_gold.py` |
| Phase 4a vector package | Implemented (`phase4a/`); `is_search_ready` requires embeddings + index **ONLINE** |
| Phase 4b GraphRAG | Implemented (`phase3/graphrag` + `phase4b` re-export); **fidelity gate** in pipeline |
| Phase 5 UI + Ask (GraphRAG-only) | Implemented; Cypher trail in UI; Ask error path restored |
| Tier 2 incremental load | **Done for pilot** via `python -m phase4a.load_tier2` (reviews/skills/goals/benefits) |

## Still pending (ops / data — not code blockers)

1. **AWS SSO + embed all reviews** (Reviews search)
   ```powershell
   aws sso login --profile Gen-AI-Dev-Team-061051234909
   $env:NEO4J_PASSWORD="change-me-local"
   python -m phase4a.run_embed --config phase2/config/pilot.yaml
   python -m phase4a.status
   ```
   Ready when embeddings exist and the vector index is **ONLINE** (`reviews_search_available: true`).

2. **Full-scale 80K–100K**
   Bronze → Silver (Glue) → Gold export/load — no `data/*/scale=full` yet.  
   Required for original Definition of Done. GraphRAG M5 at full scale still open after that.

3. **Rebuild API image** after Ask/GraphRAG changes (if using Docker)
   `docker compose -f docker/docker-compose.yml --env-file docker/.env up -d --build api`

## Recently closed

- **GraphRAG live regression (M5) — pilot:** **22/25** Tier-1 questions passed (bar 20) on 2026-07-20.  
  See [phase3/docs/graphrag_runbook.md](../phase3/docs/graphrag_runbook.md). Report: `data/gold/scale=pilot/graphrag_regression_report.json`.  
  Fidelity unit tests: `pytest tests/unit/test_graphrag_fidelity.py -q`
