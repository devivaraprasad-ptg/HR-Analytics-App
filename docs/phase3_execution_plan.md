# Phase 3 Execution Plan — Gold Graph Load + GraphRAG
**Source of truth for building Phase 3. Grounded in the actual Phase 2 Silver contract and Phase 3 handover doc — not a generic Neo4j tutorial.**

| Field | Value |
|---|---|
| Depends on | `schemas/gold_ontology.yaml`, `phase2/schemas/silver_tables.yaml`, `silver/scale={scale}/...` |
| Status | **Implemented** — Gold export/load, `validate_gold.py`, and GraphRAG live under `phase3/` (Ask AI via Phase 5). Pilot Tier 1 Gold validated; M5 regression recorded in `phase3/docs/graphrag_runbook.md`. |
| Hosting decision | Self-hosted Neo4j via Docker / EC2 (`neo4j-admin database import`) — chosen and documented in `phase3/docs/gold_runbook.md`. |

---

## 0. What "done" means (do not let scope drift from this)

Phase 3 is done when, and only when:

1. Every Tier 1 label/relationship in `schemas/gold_ontology.yaml` is loaded from Silver and passes `phase3/validate_gold.py`.
2. `PayrollSummary` and `TimecardSummary` counts reconcile against Silver (employees × pay periods).
3. A GraphRAG service answers ≥16/20 seeded questions with the generated Cypher shown.
4. The whole thing reruns from a clean pilot scale in one command sequence (see §12).

Everything below exists to get to that checklist without re-litigating decisions already made in Phase 2.

---

## 1. Frozen inputs you must not re-derive

These are already decided upstream — Phase 3 code should **read** them, never redefine them:

- Canonical employee key: `employment_id` (HR- prefix stripped in `entity_resolution.py`). All Gold `Employee` nodes key off this.
- Person/Employee split already exists in `employee_crosswalk` — this is exactly the `Person`→`Employee` split in the ontology (Person 5.2). Don't re-invent a merge.
- `pay_period_id` is the join key across `payroll_summary`, `payroll_summary_element`, `timecard_summary`, and dimension `pay_period`.
- Metadata columns `processed_at`, `pipeline_version` exist on every Silver table — **strip these before writing Gold import files**; they're Silver lineage, not graph properties. If you want load provenance in Neo4j, add a single `_loaded_at` property at import time instead, not the Silver lineage columns.
- OT rule (daily >8h rolled to period) is already baked into `timecard_summary.overtime_hours` — Phase 3 must not recompute it, only carry it through.
- `match_method` / `match_confidence` on the crosswalk are Silver audit fields — do **not** load them onto `Person`/`Employee` nodes. If a question bank query needs match confidence for debugging, query Silver directly, not the graph.

---

## 2. Repo additions (exact layout — use this, don't reorganize)

```
phase3/
  mapping/
    gold_mapping_spec.md          # frozen output of Workstream A (human-readable + table)
    node_mappings.yaml            # machine-readable: silver_table -> node label -> id field -> property list
    relationship_mappings.yaml    # machine-readable: rel type -> from label -> to label -> source table -> edge properties
  export/
    export_nodes.py               # Silver Parquet -> neo4j-admin CSV per label
    export_relationships.py       # Silver Parquet -> neo4j-admin CSV per rel type
    schema_ddl.py                 # generates constraints.cypher from node_mappings.yaml (id fields = uniqueness constraints)
  load/
    constraints.cypher            # generated, checked in for review even though generated
    bulk_import.sh                # neo4j-admin database import invocation (or aura import script — pick one, see §0)
    incremental_merge.cypher      # templated MERGE statements for post-pilot incremental updates only
  validate_gold.py                # counts, orphan checks, reconciliation, non-null checks
  jobs/
    run_export_pilot.py
    run_export_full.py
  graphrag/
    schema_text.py                # builds LLM-facing schema description from gold_ontology.yaml
    retriever.py                  # Text2CypherRetriever wiring (neo4j_graphrag + Bedrock)
    pipeline.py                   # retrieval -> Cypher exec -> answer synthesis
    question_bank.yaml            # 20 seeded questions, see §10
    run_regression.py             # runs question_bank.yaml, scores pass/fail, dumps Cypher+answers
  docs/
    gold_mapping_spec.md          # (symlink/copy target of mapping/gold_mapping_spec.md is fine)
    gold_runbook.md
    gold_validation_report.md
    graphrag_runbook.md
```

Reuse `hr_common/config.py` and `hr_common/paths.py` for reading `silver/scale={scale}/...` — do not hardcode bucket/prefix strings in `phase3/`. Add a `gold_import` prefix to `config/medallion.yaml` (mirrors the existing `bronze`/`silver`/`scripts`/`wheels` prefixes):

```yaml
prefixes:
  bronze: bronze
  silver: silver
  gold_import: gold_import     # NEW — neo4j-admin import-ready CSVs land here
  scripts: scripts/glue
  wheels: artifacts/wheels
  spark_ui_logs: spark-ui-logs
```

S3 layout addition:

```
s3://hr-poc-bronze-{account}/
  gold_import/scale={scale}/
    nodes/{Label}.csv
    rels/{TYPE}.csv
    meta/export_manifest.json     # row counts per file, for validate_gold.py cross-check
```

---

## 3. Node & relationship mapping matrix (frozen — this is Workstream A's actual output)

This is the concrete mapping the handover doc calls for in `gold_mapping_spec.md`. Every row below is derived directly from `schemas/gold_ontology.yaml` + the Silver table contract, not invented fresh.

### 3.1 Nodes

| Node label | Source Silver table | Natural key (constraint) | Notes |
|---|---|---|---|
| `LegalEntity` | `dimensions/legal_entity` | `legal_entity_id` | Tier 1, ~5 rows |
| `Division` | `dimensions/division` | `division_id` | Tier 1 |
| `Department` | `dimensions/department` | `dept_id` | carries `cost_center` |
| `Location` | `dimensions/location` | `location_id` | |
| `JobFamily` | `dimensions/job_family` | `job_family_id` | |
| `JobProfile` | `dimensions/job_profile` | `job_code` | carries `flsa_status` |
| `Position` | `dimensions/position` | `position_id` | carries `status` |
| `Grade` | `dimensions/grade` | `grade_id` | carries `min_salary`,`max_salary` |
| `Person` | `employee_crosswalk` (distinct `person_id`) | `person_id` | one row per human, supports rehire fan-out |
| `Employee` | `employee_crosswalk` | `employment_id` | drop `match_method`/`match_confidence` per §1 |
| `Assignment` | `dimensions/assignment` | `assignment_id` | effective-dated |
| `CompensationRecord` | `dimensions/compensation_record` | `comp_id` | effective-dated |
| `PayGroup` | `dimensions/pay_group` | `paygroup_id` | |
| `PayPeriod` | `dimensions/pay_period` | `pay_period_id` | join key across facts |
| `PayElement` | `dimensions/pay_element` | `pay_element_code` | |
| `PayrollSummary` | `payroll_summary` | `summary_id` | graph-resident aggregate, not raw txns |
| `Schedule` | `dimensions/schedule` | `schedule_id` | |
| `TimecardSummary` | `timecard_summary` | `timecard_id` | graph-resident aggregate, not raw punches |
| `AbsenceRequest` | `dimensions/absence_request` | `leave_id` | |
| `PerformanceReview` | `dimensions/performance_review` | `review_id` | **Tier 2 — load after Tier 1 validated** |
| `Goal` | `dimensions/goal` | `goal_id` | Tier 2 |
| `Skill` | `dimensions/skill` | `skill_id` | Tier 2, small catalog (~150 rows) |
| `BenefitPlan` | `dimensions/benefit_plan` | `plan_id` | Tier 2 |
| `BenefitEnrollment` | `dimensions/benefit_enrollment` | `enrollment_id` | Tier 2 |

### 3.2 Relationships

| Type | From → To | Source | Edge properties |
|---|---|---|---|
| `HAS_DIVISION` | LegalEntity → Division | `dimensions/division.legal_entity_id` FK | — |
| `HAS_DEPARTMENT` | Division → Department | `dimensions/department.division_id` FK | — |
| `LOCATED_AT` | Department → Location | `dimensions/department.location_id` FK | — |
| `HAS_PROFILE` | JobFamily → JobProfile | `dimensions/job_profile.job_family_id` FK | — |
| `CLASSIFIED_AS` | Position → JobProfile | `dimensions/position.job_code` FK | — |
| `BELONGS_TO` | Position → Department | `dimensions/position.dept_id` FK | — |
| `GRADED_AT` | Position → Grade | `dimensions/position.grade_id` FK | — |
| `HAS_EMPLOYMENT` | Person → Employee | `employee_crosswalk` (person_id, employment_id) | — |
| `HAS_ASSIGNMENT` | Employee → Assignment | `dimensions/assignment.employment_id` FK | — |
| `FOR_POSITION` | Assignment → Position | `dimensions/assignment.position_id` FK | — |
| `REPORTS_TO` | Assignment → Employee (manager) | `dimensions/assignment.manager_employment_id` FK | `effective_start`, `effective_end` — **build this from Assignment date range, not a separate table** |
| `HAS_COMPENSATION` | Employee → CompensationRecord | `dimensions/compensation_record.employment_id` FK | — |
| `MEMBER_OF` | Employee → PayGroup | `employee_crosswalk` / dimension join | — |
| `HAS_PERIOD` | PayGroup → PayPeriod | `dimensions/pay_period.paygroup_id` FK | — |
| `HAS_PAYROLL_SUMMARY` | Employee → PayrollSummary | `payroll_summary.employment_id` FK | — |
| `FOR_PERIOD` (payroll) | PayrollSummary → PayPeriod | `payroll_summary.pay_period_id` FK | — |
| `INCLUDES_ELEMENT` | PayrollSummary → PayElement | `payroll_summary_element` | `amount` — **this table becomes a relationship file, not a node** |
| `ASSIGNED_SCHEDULE` | Employee → Schedule | dimension join | — |
| `HAS_TIMECARD` | Employee → TimecardSummary | `timecard_summary.employment_id` FK | — |
| `FOR_PERIOD` (timecard) | TimecardSummary → PayPeriod | `timecard_summary.pay_period_id` FK | — |
| `REQUESTED_LEAVE` | Employee → AbsenceRequest | `dimensions/absence_request.employment_id` FK | — |
| `REVIEWED_IN` | Employee → PerformanceReview | Tier 2 | — |
| `HAS_GOAL` | Employee → Goal | Tier 2 | — |
| `HAS_SKILL` | Employee → Skill | Tier 2 | `proficiency` |
| `ENROLLED_IN` | Employee → BenefitEnrollment | Tier 2 | — |
| `FOR_PLAN` | BenefitEnrollment → BenefitPlan | Tier 2 | — |

**Explicit callout:** `payroll_summary_element` is the one table that does NOT become a node — it becomes the `INCLUDES_ELEMENT` relationship file with `amount` as an edge property. Get this wrong and you'll end up with an unnecessary node type that breaks the ontology contract.

---

## 4. Constraints & indexes (generate this, don't hand-write per label)

`phase3/export/schema_ddl.py` should generate `phase3/load/constraints.cypher` mechanically from `node_mappings.yaml`'s natural-key column — one `CREATE CONSTRAINT ... IS UNIQUE` per label from §3.1. Example of what it must produce (hand-check this against the generator, don't diverge):

```cypher
CREATE CONSTRAINT legal_entity_id IF NOT EXISTS FOR (n:LegalEntity) REQUIRE n.legal_entity_id IS UNIQUE;
CREATE CONSTRAINT division_id IF NOT EXISTS FOR (n:Division) REQUIRE n.division_id IS UNIQUE;
CREATE CONSTRAINT dept_id IF NOT EXISTS FOR (n:Department) REQUIRE n.dept_id IS UNIQUE;
CREATE CONSTRAINT location_id IF NOT EXISTS FOR (n:Location) REQUIRE n.location_id IS UNIQUE;
CREATE CONSTRAINT job_family_id IF NOT EXISTS FOR (n:JobFamily) REQUIRE n.job_family_id IS UNIQUE;
CREATE CONSTRAINT job_code IF NOT EXISTS FOR (n:JobProfile) REQUIRE n.job_code IS UNIQUE;
CREATE CONSTRAINT position_id IF NOT EXISTS FOR (n:Position) REQUIRE n.position_id IS UNIQUE;
CREATE CONSTRAINT grade_id IF NOT EXISTS FOR (n:Grade) REQUIRE n.grade_id IS UNIQUE;
CREATE CONSTRAINT person_id IF NOT EXISTS FOR (n:Person) REQUIRE n.person_id IS UNIQUE;
CREATE CONSTRAINT employment_id IF NOT EXISTS FOR (n:Employee) REQUIRE n.employment_id IS UNIQUE;
CREATE CONSTRAINT assignment_id IF NOT EXISTS FOR (n:Assignment) REQUIRE n.assignment_id IS UNIQUE;
CREATE CONSTRAINT comp_id IF NOT EXISTS FOR (n:CompensationRecord) REQUIRE n.comp_id IS UNIQUE;
CREATE CONSTRAINT paygroup_id IF NOT EXISTS FOR (n:PayGroup) REQUIRE n.paygroup_id IS UNIQUE;
CREATE CONSTRAINT pay_period_id IF NOT EXISTS FOR (n:PayPeriod) REQUIRE n.pay_period_id IS UNIQUE;
CREATE CONSTRAINT pay_element_code IF NOT EXISTS FOR (n:PayElement) REQUIRE n.pay_element_code IS UNIQUE;
CREATE CONSTRAINT summary_id IF NOT EXISTS FOR (n:PayrollSummary) REQUIRE n.summary_id IS UNIQUE;
CREATE CONSTRAINT schedule_id IF NOT EXISTS FOR (n:Schedule) REQUIRE n.schedule_id IS UNIQUE;
CREATE CONSTRAINT timecard_id IF NOT EXISTS FOR (n:TimecardSummary) REQUIRE n.timecard_id IS UNIQUE;
CREATE CONSTRAINT leave_id IF NOT EXISTS FOR (n:AbsenceRequest) REQUIRE n.leave_id IS UNIQUE;
-- Tier 2, apply only once Tier 1 load is validated:
CREATE CONSTRAINT review_id IF NOT EXISTS FOR (n:PerformanceReview) REQUIRE n.review_id IS UNIQUE;
CREATE CONSTRAINT goal_id IF NOT EXISTS FOR (n:Goal) REQUIRE n.goal_id IS UNIQUE;
CREATE CONSTRAINT skill_id IF NOT EXISTS FOR (n:Skill) REQUIRE n.skill_id IS UNIQUE;
CREATE CONSTRAINT plan_id IF NOT EXISTS FOR (n:BenefitPlan) REQUIRE n.plan_id IS UNIQUE;
CREATE CONSTRAINT enrollment_id IF NOT EXISTS FOR (n:BenefitEnrollment) REQUIRE n.enrollment_id IS UNIQUE;
```

Run this **before** bulk import if using `neo4j-admin database import` (constraints on an empty DB are cheap); if using AuraDB's import path, confirm whether constraints must be applied pre- or post-load via the console — this differs from self-hosted and is part of the §0 decision.

---

## 5. Export file format (neo4j-admin CSV headers — get this exact or the import silently mis-types columns)

`phase3/export/export_nodes.py`, per label, must write a header row like:

```
employment_id:ID(Employee),hire_date:date,termination_date:date,employee_type,worker_status,:LABEL
```

`phase3/export/export_relationships.py`, per relationship type, must write:

```
:START_ID(Employee),:END_ID(Assignment),:TYPE
```

For `REPORTS_TO` and `INCLUDES_ELEMENT` (the two edges with properties), add the property columns after `:TYPE`:

```
:START_ID(Assignment),:END_ID(Employee),effective_start:date,effective_end:date,:TYPE
:START_ID(PayrollSummary),:END_ID(PayElement),amount:float,:TYPE
```

Write `phase3/export/export_nodes.py` and `export_relationships.py` to read Silver via `hr_common.paths`, apply the mapping in `node_mappings.yaml` / `relationship_mappings.yaml`, and output partitioned CSV under `gold_import/scale={scale}/...`. Emit `meta/export_manifest.json` with row counts per file — `validate_gold.py` diffs this against actual Neo4j counts post-load.

---

## 6. Load strategy — resolve the §0 decision first

**Option A — self-hosted Neo4j on EC2:**
- `phase3/load/bulk_import.sh` runs `aws s3 sync s3://.../gold_import/scale={scale}/ /import/staging/` then `neo4j-admin database import full --nodes=... --relationships=... neo4j`.
- Fastest, most control, matches the original spec's stated preference ("neo4j-admin import... at this scale").
- Requires sizing the EC2 instance per Neo4j's calculator (Section 6 of the original ontology doc flags this as unresolved).

**Option B — AuraDB Professional:**
- Use Aura's console/CLI bulk-import-from-cloud-storage path instead of `neo4j-admin`.
- `bulk_import.sh` becomes a call to Aura's import tooling pointed at the same `gold_import/scale={scale}/` S3 prefix.
- Confirm Aura Professional's current node/relationship import limits before committing — do this as a 30-minute spike, not an assumption.

**Decide this in Workstream C, day 1, before writing `bulk_import.sh`.** Everything upstream (mapping, export format) is identical either way, so this doesn't block Workstreams A/B.

Load order (matches ontology doc guidance — Tier 1 first, validate, then Tier 2):
1. All Tier 1 nodes
2. All Tier 1 relationships
3. Run `validate_gold.py --tier 1`
4. Tier 2 nodes + relationships
5. Run `validate_gold.py --tier 2`

---

## 7. `validate_gold.py` — concrete checks, not placeholders

| Check | Query shape |
|---|---|
| Node counts by label | `MATCH (n:Employee) RETURN count(n)` per label, diff vs `export_manifest.json` |
| Orphan `Assignment` | `MATCH (a:Assignment) WHERE NOT (a)-[:FOR_POSITION]->() RETURN count(a)` — must be 0 |
| Orphan `PayrollSummary` | `MATCH (p:PayrollSummary) WHERE NOT (p)-[:FOR_PERIOD]->() OR NOT ()-[:HAS_PAYROLL_SUMMARY]->(p) RETURN count(p)` — must be 0 |
| `REPORTS_TO` sanity | no employee reports to themselves; no cycles longer than org depth (~8) |
| Reconciliation sample | pick 3 `pay_period_id`s, sum `PayrollSummary.gross_pay` in graph vs `payroll_summary` Parquet aggregate — must match exactly |
| Reconciliation sample | same for `TimecardSummary.total_hours`/`overtime_hours` |
| Mandatory non-null | `employment_id`, `person_id`, `pay_period_id` non-null everywhere they're a key |
| Duplicate keys | 0 duplicate `employment_id`, `person_id`, `assignment_id`, `summary_id`, `timecard_id` |

Output to `phase3/docs/gold_validation_report.md`, same style as `silver_validation_report.md`.

---

## 8. GraphRAG build order (concrete, Bedrock-specific)

1. **Schema text generator** (`phase3/graphrag/schema_text.py`): parse `schemas/gold_ontology.yaml` into the plain-text schema block the LLM needs (labels, relationship types, key properties, cardinality notes like "REPORTS_TO is effective-dated on the edge"). Do this from the YAML, not by hand, so it never drifts from what's actually loaded.
2. **Bedrock access check**: confirm model access for a chat model and (later, Tier 2 only) an embedding model in the target region. One throwaway script that calls `converse` and prints output — do this before touching `neo4j_graphrag`.
3. **`Text2CypherRetriever` wiring** (`phase3/graphrag/retriever.py`): `neo4j_graphrag.retrievers.Text2CypherRetriever` with the Bedrock LLM wrapper and the schema text from step 1.
4. **Pilot-scale smoke test**: run 5 trivial questions ("how many employees in Engineering job family?") against the pilot graph before the full-scale load exists. Cheap to catch schema-text bugs here.
5. **`pipeline.py`**: wraps retriever output (Cypher + rows) into a final answer synthesis call, always returning `{answer, cypher, rows_returned, latency_ms}`.
6. **`question_bank.yaml`**: see §10 — build this alongside step 4, not after.
7. **`run_regression.py`**: runs the full bank, scores against expected-answer *shape* (not exact string — e.g. "top job family name is one of top-3 by row count" rather than an exact literal), dumps a report to `phase3/docs/graphrag_runbook.md`.
8. **Only after full-scale Gold load passes validation**, rerun the full regression bank at scale and record latency — this is the number that goes in the runbook, not the pilot latency.

Vector search (Tier 2, PerformanceReview embeddings) is **optional inside Phase 3** — only build it if Tier 2 load (Workstream, step 4 above) lands in time. If it slips, it's a clean Phase 4a follow-on; don't let it block the Text2Cypher path, which is the actual Definition-of-Done blocker.

---

## 9. `question_bank.yaml` — the 20 seeded questions, mapped to actual ontology traversals

Write these as the literal seed content, not placeholders — each maps to a specific path in §3.2 so you know immediately which relationship is broken if one fails.

**Tier 1 — org & structure (traversal only, no aggregation):**
1. How many employees are in the Engineering job family? → `JobFamily→JobProfile→Position→Assignment→Employee`
2. Which department has the most open (vacant) positions? → `Position.status='vacant'` grouped by `BELONGS_TO`
3. List the divisions under [LegalEntity X]. → `HAS_DIVISION`

**Tier 1 — employment history (uses effective-dating, the whole point of Assignment):**
4. How many assignments has employee [X] had over their tenure? → `HAS_ASSIGNMENT` count
5. Which job families have the highest promotion rate into management positions? → requires comparing successive `Assignment.effective_start_date` per employee against `Position`/`JobProfile` seniority — this is the flagship multi-hop question from the original spec, keep it in the bank
6. Who currently reports to [manager X]? → `REPORTS_TO` filtered on current effective range
7. Which managers have the largest span of control, and how has that changed over the last year? → `REPORTS_TO` with effective-date filter across two time windows

**Tier 1 — compensation:**
8. What is the average base salary by grade? → `CompensationRecord→Employee→Assignment→Position→Grade`
9. Which departments show the largest compensation compression within grade? → variance of `CompensationRecord.base_salary` grouped by `Grade` within `Department`
10. Has employee [X]'s salary changed in the last year? → `CompensationRecord` effective-date range scan

**Tier 1 — payroll:**
11. What was total gross pay for [Department] in [pay period]? → `PayrollSummary→FOR_PERIOD→PayPeriod`, filtered via `Position→BELONGS_TO→Department`
12. Which pay element contributes most to net pay variance? → `INCLUDES_ELEMENT` aggregation
13. Are there employees with negative or zero net pay in the last period? → `PayrollSummary.net_pay` filter

**Tier 1 — time & attendance:**
14. Which departments have the highest aggregate overtime hours? → `TimecardSummary.overtime_hours` grouped via `Employee→Position→Department`
15. How many exception-flagged timecards were there last quarter? → `TimecardSummary.exception_flag`
16. What is the average total hours per pay period for [PayGroup]? → `HAS_TIMECARD→FOR_PERIOD`

**Tier 1 — leave:**
17. How many employees are currently on approved FMLA leave? → `AbsenceRequest.leave_type='FMLA'`, `status='approved'`

**Tier 2 (only once loaded — mark these `tier: 2` in the YAML so regression can skip them until ready):**
18. What is the average performance rating by job family? → `REVIEWED_IN→PerformanceReview`
19. Which skills are most common among employees rated in the top performance tier? → `HAS_SKILL` + `PerformanceReview`
20. What percentage of employees are enrolled in a medical benefit plan? → `ENROLLED_IN→FOR_PLAN`

Pass bar per the handover doc: **≥16/20 correct**, and Tier 2 questions (18–20, plus whichever Tier-2-dependent ones) don't count against the bar if Tier 2 hasn't landed yet — note this explicitly in `graphrag_runbook.md` so "16/20" isn't misread as a regression when it's actually a scoping decision.

---

## 10. Milestone checklist (concrete exit criteria per milestone, not vibes)

- [x] **M1 — Mapping spec approved**: `phase3/mapping/gold_mapping_spec.md` reviewed against §3 of this doc; `node_mappings.yaml`/`relationship_mappings.yaml` committed; `constraints.cypher` generated and diffed against §4.
- [x] **M2 — Pilot export generated**: `export_nodes.py`/`export_relationships.py` run against `silver/scale=pilot/`; `export_manifest.json` row counts sanity-checked by hand against `silver_validation_report.md` pilot numbers.
- [x] **M3 — Pilot graph loaded + validated**: §0 decision made; constraints applied; bulk import run; `validate_gold.py` all-green on pilot; `gold_validation_report.md` drafted.
- [ ] **M4 — Full-scale load executed**: same export/load path rerun at full scale (92.7K employees / ~4.68M `PayrollSummary` / ~4.68M `TimecardSummary` per the original volume targets); runtime + node/rel counts captured in runbook.
- [x] **M5 — GraphRAG demo passes (pilot)**: `run_regression.py` scored **22/25** Tier-1-eligible on 2026-07-20 (bar 20); recorded in `phase3/docs/graphrag_runbook.md`. Full-scale M5 still open after M4.
- [x] **M6 — Runbooks finalized (pilot)**: `gold_runbook.md`, `gold_validation_report.md`, `graphrag_runbook.md` committed with pilot numbers (Bedrock model id aligned to Haiku 4.5).

---

## 11. Risks specific to this codebase (beyond the generic table in the handover doc)

| Risk | Why it's specific to this repo | Mitigation |
|---|---|---|
| `payroll_summary_element` accidentally modeled as a node instead of a relationship | It's the one table in the Silver contract that maps to an edge, not a node — easy to get wrong by pattern-matching the other `dimensions/*` tables | Call it out explicitly in `node_mappings.yaml` review; add an assertion in `validate_gold.py` that no `PayElement` count exceeds the small dimension catalog size (~30) |
| `REPORTS_TO` built as a node-derived edge instead of edge-property-dated | Original ontology puts effective dates *on the relationship*, but Silver's `assignment` table stores them as columns — mapping code needs to lift them onto the edge, not create a separate join node | Unit test in `tests/unit/test_export_relationships.py` asserting `effective_start`/`effective_end` appear as edge properties, not node properties |
| Neo4j hosting decision (§0) blocks Workstream C silently | Handover doc left this explicitly open ("confirm whether this requires self-hosting... or AuraDB supports equivalent path") | Force this as a scheduled Day-1 spike (§12), not an assumption baked into `bulk_import.sh` |
| Tier 2 load timing gates GraphRAG "done" perception | Question bank has Tier 2 questions (18–20); if Tier 2 slips, regression score looks artificially low unless scoped correctly | Tag questions by tier in `question_bank.yaml`; report Tier 1-only pass rate as the actual M5 gate |
| Silver lineage columns (`processed_at`, `pipeline_version`, `match_method`, `match_confidence`) leaking into Gold node properties | Copy-paste export code is likely to carry these through by default since they're present on every Silver row | Explicit strip-list in `export_nodes.py`, enforced by a unit test that fails if any excluded column appears in output CSV headers |

---

## 12. Week 1 sprint (the actual "vibe code this first" sequence)

Follow this order — each day's output unblocks the next, and nothing here requires the hosting decision to be made until Day 3.

**Day 1:**
- Write `phase3/mapping/gold_mapping_spec.md` + `node_mappings.yaml` + `relationship_mappings.yaml` from §3 of this doc.
- Spike the §0 hosting decision in parallel (EC2 sizing calc vs Aura import limits) — timebox to a few hours, decide, write it down in `phase3/docs/gold_runbook.md` as a decision record.

**Day 2:**
- Write `export_nodes.py` + `export_relationships.py` against `silver/scale=pilot/`.
- Write `schema_ddl.py` to generate `constraints.cypher` from `node_mappings.yaml`.
- Unit tests per the risk table in §11 (strip-list test, `REPORTS_TO` edge-property test).

**Day 3:**
- Implement `bulk_import.sh` per the §0 decision made Day 1.
- Apply constraints, run pilot bulk import.

**Day 4:**
- Write `validate_gold.py` (§7 checks) and run against pilot graph.
- Fix any mapping bugs it surfaces before moving further.

**Day 5:**
- Manually run 10 questions from §9 (Tier 1 subset) against the pilot graph via plain Cypher (no GraphRAG yet) — this validates the *ontology* is queryable before you add an LLM on top of it. Capture the Cypher you hand-wrote; it becomes the expected-shape reference for `run_regression.py` later.

By end of Week 1 you should have de-risked: mapping correctness, hosting decision, load mechanics, and ontology query-ability — exactly the four things the handover doc's "first sprint" section calls out, but now with the actual file names and checks to build against.

---

## 13. Command quick reference (extend the existing Phase 1/2 block, don't replace it)

```bash
# Pilot export (new)
python -m phase3.jobs.run_export_pilot --config phase2/config/pilot.yaml

# Constraints + pilot load (new — exact command depends on §0 decision)
cypher-shell -f phase3/load/constraints.cypher
bash phase3/load/bulk_import.sh --scale pilot

# Gold validation (new)
python -m phase3.validate_gold --scale pilot --tier 1

# GraphRAG regression (new)
python -m phase3.graphrag.run_regression --scale pilot --tier 1

# Full scale (after M3 passes)
python -m phase3.jobs.run_export_full --config phase2/config/full.yaml
bash phase3/load/bulk_import.sh --scale full
python -m phase3.validate_gold --scale full --tier 1
python -m phase3.graphrag.run_regression --scale full --tier 1

# Tier 2 (after Tier 1 fully validated)
python -m phase3.validate_gold --scale full --tier 2
python -m phase3.graphrag.run_regression --scale full --tier 2
```
