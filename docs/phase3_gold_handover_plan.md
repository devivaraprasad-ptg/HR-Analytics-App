# Phase 3 Gold Handover Plan

## Document purpose

This document is the handover package for the next team. It explains where the project stands after Phase 1 and Phase 2, what is already implemented, what is validated, what remains open, and how to execute Phase 3 (Neo4j Gold load + GraphRAG) without re-discovering prior decisions.

---

## 1) Executive snapshot

- Project scope: synthetic enterprise HR analytics platform (HR + Kronos + ADP), medallion pipeline on AWS, Gold graph model in Neo4j, and GraphRAG question answering.
- Current status:
  - Phase 1 (Bronze): implemented and pilot validated.
  - Phase 2 (Silver): code implemented, pilot validation report passed, infra and Glue workflow added.
  - Phase 3 (Gold): not started in code yet; this document is the execution plan.
- Core contract into Phase 3:
  - Silver outputs under `silver/scale={scale}/...`
  - Canonical ontology contract in `schemas/gold_ontology.yaml`
  - Summary facts for graph are `PayrollSummary` and `TimecardSummary`; raw transactional facts remain lakehouse-only.

---

## 2) Current project progress in detail

## 2.1 Codebase structure and migration status

The repository has already been restructured from legacy phase naming into:

- `phase1/`: Bronze generator, validation, S3 upload
- `phase2/`: Silver transformations, local runner, Glue entrypoints, Silver validation
- `hr_common/`: shared runtime/config/path/schema helpers used by Glue jobs and local execution
- `infra/`: single CDK stack (`HrAnalytics`) extended for Silver infrastructure
- `schemas/gold_ontology.yaml`: source-of-truth graph contract

This means the Phase 2 "Phase A migration" objective is effectively present in the code layout.

## 2.2 What Phase 1 already delivers (Bronze)

Implemented behavior:

- Synthetic generation for pilot and full scale from `phase1/generator/`.
- Source simulation:
  - HR dimension-style exports (CSV)
  - Kronos punches (Parquet partitioned by `punch_date`)
  - ADP payroll transactions (Parquet partitioned by `adp_pay_period_id`)
- Controlled mismatch injection (~10%) to exercise entity resolution in downstream phases.
- Validation command:
  - `python -m phase1.validate_bronze --config phase1/config/pilot.yaml`
  - `python -m phase1.validate_bronze --config phase1/config/full.yaml`

Pilot evidence already documented in `phase1/docs/pilot_validation_report.md`:

- Row counts were within expected ranges.
- FK integrity passed for HR assignment relations.
- Mismatch rate was approximately 10%.
- Bronze schema and partition layout checks passed.

Open operational note:

- The pilot report still contains an unchecked "approval to proceed full scale" line item. Treat this as documentation workflow debt, not a code blocker.

## 2.3 What Phase 2 already delivers (Silver)

Implemented behavior (code + docs + infra):

- Silver transforms:
  - `phase2/pipeline/entity_resolution.py`
  - `phase2/pipeline/conform_dimensions.py`
  - `phase2/pipeline/payroll_summary.py`
  - `phase2/pipeline/timecard_summary.py`
- Local orchestrator:
  - `phase2/jobs/run_local.py`
- Glue job wrappers:
  - `phase2/jobs/silver_entity_resolution.py`
  - `phase2/jobs/silver_dimensions.py`
  - `phase2/jobs/silver_payroll_summary.py`
  - `phase2/jobs/silver_timecard_summary.py`
- Validation:
  - `phase2/validate_silver.py`
- Silver schema contract:
  - `phase2/schemas/silver_tables.yaml`

Key business rules already encoded:

- Overtime is daily hours above 8h, rolled up to pay period.
- Gross pay is earnings-category sum.
- Net pay is sum of all payroll transaction amounts.
- Full-scale guardrails emphasize partition-pruned reads and no driver-level `collect()`/`toPandas()` behavior.

Validation evidence:

- `phase2/docs/silver_validation_report.md` indicates pilot validation passed.
- Full-scale path is documented to run via Glue workflow and then validate from `phase2/validate_silver.py`.

## 2.4 Infrastructure status

Single-stack deployment pattern is preserved and extended:

- Stack: `infra/hr_analytics_stack.py`
- Added reusable job factory:
  - `infra/glue_job_factory.py`
- Glue job registration + defaults:
  - `infra/glue_jobs.py`
- Shared config consumed by infra and runtime:
  - `config/medallion.yaml`
  - `infra/constants.py`
  - `hr_common/config.py`

Operational features already defined:

- Prefix-scoped IAM for Glue execution role.
- Glue workflow with step dependencies.
- EventBridge + SNS alerts for failed/timeouts/stopped Glue jobs.
- Spark UI logs path and runbook guidance.

## 2.5 Data contract ready for Phase 3

`schemas/gold_ontology.yaml` defines:

- Tier 1 nodes: org, employment, payroll, and time dimensions.
- Tier 2 nodes: performance, goals, skills, benefits.
- Canonical relationships between these entities.
- Explicit lakehouse-only facts:
  - `time_punch`
  - `payroll_transaction`
- Explicit graph summary classes:
  - `TimecardSummary`
  - `PayrollSummary`

This is the primary modeling contract for Gold load and must stay in sync with any future Silver schema updates.

## 2.6 Known gaps before/within Phase 3

- No checked-in `phase3/` package yet (jobs, mapping, bulk-load scripts, validation not created).
- No Neo4j import/export manifests generated from Silver yet.
- No graph validation suite yet (counts, referential coverage, relationship integrity, sample query correctness).
- No GraphRAG service or front-end integration yet.
- No Phase 3 runbook/cost benchmark document yet.

---

## 3) Phase 3 objective and definition of done

## 3.1 Objective

Load conformed Silver outputs into Neo4j as the Gold knowledge graph aligned with `schemas/gold_ontology.yaml`, then enable graph-grounded Q&A (GraphRAG) with explainable query trail.

## 3.2 Definition of done

Phase 3 is complete when all items below are true:

1. Gold graph contains all required Tier 1 entities and relationships from Silver.
2. Graph summary entities (`PayrollSummary`, `TimecardSummary`) are loaded and queryable.
3. Graph validation checks pass (counts, orphan checks, relationship integrity, sampled reconciliation back to Silver).
4. At least one repeatable bulk-load path is automated and documented (local or AWS execution mode).
5. GraphRAG API flow runs end-to-end for a representative question bank.
6. Runbook includes sizing guidance, runtime expectations, and failure recovery steps.

---

## 4) Phase 3 implementation plan

## 4.1 Proposed repository additions

Create the minimum new footprint:

- `phase3/`
  - `mapping/` (Silver -> Neo4j node/relationship mapping definitions)
  - `export/` (Silver extracts for bulk import files)
  - `load/` (Neo4j bulk import and/or batched Cypher loaders)
  - `validate_gold.py` (post-load validation checks)
  - `jobs/` (optional wrappers for local/AWS execution)
- `phase3/docs/`
  - `gold_runbook.md`
  - `gold_validation_report.md`
  - `graphrag_runbook.md`

Use `hr_common` helpers where possible for config/path loading; do not duplicate medallion parsing logic.

## 4.2 Workstreams and sequence

### Workstream A - Gold data contract freeze (1-2 days)

- Confirm final Phase 3 input tables from Silver:
  - `employee_crosswalk`
  - `dimensions/*`
  - `payroll_summary`
  - `payroll_summary_element`
  - `timecard_summary`
- Freeze node and relationship mapping matrix from `schemas/gold_ontology.yaml`.
- Define required uniqueness constraints and indexes in Neo4j.

Deliverable:

- `phase3/docs/gold_mapping_spec.md`

### Workstream B - Silver to importable Gold datasets (2-4 days)

- Build export jobs that transform Silver Parquet into import-ready node/relationship files.
- Keep transformations deterministic and idempotent by key.
- Include `pipeline_version` and `processed_at` lineage columns where useful for traceability.

Deliverables:

- `phase3/export/*`
- Deterministic output layout (for example: `data/gold_import/scale={scale}/{nodes|rels}/...`)

### Workstream C - Neo4j load path (2-4 days)

- Implement one primary load strategy:
  - Preferred at this scale: offline bulk import for initial load.
  - Secondary: batched incremental Cypher `MERGE` for updates.
- Add constraint/index bootstrap script before ingestion.
- Record load runtime and throughput metrics.

Deliverables:

- `phase3/load/*`
- repeatable `make`/CLI command sequence in runbook

### Workstream D - Gold validation (2-3 days)

- Build `phase3/validate_gold.py` checks:
  - expected node counts by label
  - expected relationship counts by type
  - no orphan key references for critical relationships
  - sampled reconciliation to Silver aggregates
  - mandatory property non-null checks

Deliverables:

- `phase3/validate_gold.py`
- `phase3/docs/gold_validation_report.md`

### Workstream E - GraphRAG service and question bank (3-5 days)

- Implement minimal GraphRAG orchestration:
  - Text-to-Cypher generation
  - query execution
  - grounded answer synthesis
  - response includes generated Cypher for explainability
- Build seeded question bank covering:
  - org hierarchy traversal
  - compensation/pay-period summaries
  - overtime and exception-related questions
  - tier2 entities (skills/performance) where loaded

Deliverables:

- GraphRAG service module/scripts
- `phase3/docs/graphrag_runbook.md`
- regression question bank with expected-answer shape

---

## 5) Phase 3 milestone checklist

- [ ] M1: Gold mapping spec approved
- [ ] M2: Import-ready node/relationship exports generated from pilot Silver
- [ ] M3: Neo4j pilot graph loaded and validated
- [ ] M4: Full-scale graph load executed with runtime/cost captured
- [ ] M5: GraphRAG end-to-end demo questions pass
- [ ] M6: Runbooks + handoff docs finalized

---

## 6) Validation and acceptance criteria for next team

The next team should not call Phase 3 "done" unless these checks are automated and passing:

1. **Data integrity**
   - No duplicate natural keys for primary entities (`Employee`, `Person`, `Department`, `PayPeriod`, etc.).
   - Relationship endpoints exist for all critical relationship types.
2. **Reconciliation**
   - `PayrollSummary` and `TimecardSummary` samples match Silver source aggregates.
3. **Performance**
   - Pilot load and full-scale load runtimes are recorded.
   - At least one benchmark query set is measured and tracked.
4. **Operability**
   - Clear re-run strategy (full refresh vs incremental).
   - Failure recovery steps documented for interrupted loads.
5. **Explainability**
   - GraphRAG responses include underlying Cypher or query trace.

---

## 7) Risks and mitigations for Phase 3

| Risk | Impact | Mitigation |
|------|--------|------------|
| Ontology drift between Silver and Gold mappings | Incorrect graph model, broken queries | Freeze mapping spec and gate changes through schema review |
| Full-scale import runtime too high | Delivery delay | Pilot with realistic subsets, tune indexes/constraints and import batch size |
| Memory pressure during import | Load failures | Prefer bulk import path, partition export files by label/type |
| Ambiguous employee identity in relationships | Incorrect joins | Reuse canonical `employment_id` and crosswalk conventions from Silver |
| GraphRAG hallucination or wrong traversal | Low trust in answers | Force generated Cypher exposure + question-bank regression |

---

## 8) Suggested first sprint for incoming team (practical start)

Week 1 should focus on reducing uncertainty, not broad feature spread:

1. Finalize `gold_mapping_spec.md` from existing ontology and Silver outputs.
2. Implement pilot export + pilot Neo4j load for Tier 1 only.
3. Build `validate_gold.py` for counts + orphan checks.
4. Run 10 curated business questions manually against pilot graph and capture Cypher.

If these 4 tasks are complete, the team will have de-risked Phase 3 architecture and can scale execution confidently in Week 2+.

---

## 9) Handover commands quick reference

```bash
# Install
pip install -r requirements-glue.txt
pip install -e .

# Bronze checks
python -m phase1.validate_bronze --config phase1/config/pilot.yaml
python -m phase1.validate_bronze --config phase1/config/full.yaml

# Silver pilot
python -m phase2.jobs.run_local --config phase2/config/pilot.yaml --steps all
python -m phase2.validate_silver --config phase2/config/pilot.yaml

# Silver full scale (AWS)
pip wheel . -w dist/
cd infra
cdk deploy HrAnalytics
aws glue start-workflow-run --name hr-silver-workflow --region us-west-2
python -m phase2.validate_silver --config phase2/config/full.yaml
```

---

## 10) Ownership note

This handover assumes Phase 2 remains the authoritative upstream for Gold. Any Phase 3 team changes to IDs, mapping semantics, or summary definitions must be coordinated back into Silver contracts first, otherwise Gold correctness and GraphRAG reliability will degrade.
