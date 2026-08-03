# Phase 2 — Silver Pipeline (Production Plan)

| Field | Value |
|-------|-------|
| **Status** | Approved for implementation |
| **Last updated** | 2026-07-07 |
| **Prerequisite** | Phase 1 Bronze complete — full scale validated (`data/bronze/scale=full/validation_report.json`) |
| **Next phase** | Phase 3 — Neo4j Gold load |

---

## Overview

Phase 2 transforms validated Bronze data (HR / Kronos / ADP) into conformed Silver Parquet on S3: entity resolution, dimension conformation, and payroll/timecard aggregations. Execution is **AWS Glue PySpark** at full scale (91.7M punches), orchestrated by a Glue Workflow in the **existing single CDK stack**.

---

## Goal and definition of done

Transform validated Bronze (`data/bronze/scale=full/` — 92.7K employees, 91.7M punches, 4M payroll lines) into conformed Silver Parquet on S3, ready for Phase 3 Neo4j load.

**Done when:**

- Repo reorganized under `phase1/` and `phase2/` with shared `hr_common/`
- Silver written to `s3://{bucket}/silver/scale={scale}/...` with `processed_at` + `pipeline_version` on all outputs
- Glue Workflow runs full scale without driver OOM
- `validate_silver.py` passes (keys, match rate, reconciliation, FK, schema)
- CDK single stack extended via **reusable Glue Job factory**, prefix-scoped IAM, CloudWatch alarms
- Unit tests pass for ER rules and aggregation logic
- Runbook documents OT rule, DPU sizing, runtime, and cost

---

## Implementation checklist

- [ ] **Phase A** — Migrate `phase1_bronze/` → `phase1/`; add `config/medallion.yaml`, `hr_common/`, `pyproject.toml`; verify bronze validation on full data
- [ ] **Phase B** — Create `silver_tables.yaml`, bookmark-ready `bronze_reader`/`silver_writer`, `metadata.py`
- [ ] **Phase C** — Entity resolution rule engine + `conform_dimensions`; unit tests; local pilot runner
- [ ] **Phase D** — `payroll_summary` + `payroll_summary_element` with partition pruning; unit tests
- [ ] **Phase E** — Partition-safe `timecard_summary` (IN/OUT hours, daily OT > 8h rule); unit tests
- [ ] **Phase F** — `GlueJobFactory`, `glue_jobs.py`, prefix-scoped IAM, script/wheel deploy, catalog, workflow, CloudWatch alarms
- [ ] **Phase G** — `validate_silver.py` on full scale; `silver_runbook.md`; `silver_validation_report.md`

---

## Repository layout

Code lives in phase folders; **data stays at repo root** (no move of existing `data/bronze/scale=full/`).

```text
HR/
  config/
    medallion.yaml              # single source of truth: prefixes, DB name, Glue defaults
  phase1/                       # renamed from phase1_bronze/
    generator/, s3/, validate_bronze.py
    config/pilot.yaml, full.yaml
    schemas/bronze_tables.yaml
    docs/
  phase2/
    pipeline/                   # PySpark transforms (Glue + local)
      io/                       # bookmark-ready bronze_reader, silver_writer
      entity_resolution.py
      conform_dimensions.py
      payroll_summary.py
      timecard_summary.py
    jobs/                       # thin Glue entrypoints
    validate_silver.py
    config/, schemas/silver_tables.yaml, docs/silver_runbook.md
  hr_common/                    # shared runtime library (wheel for Glue)
    config.py, paths.py, spark.py, metadata.py
  schemas/gold_ontology.yaml    # shared Phase 2–3 contract
  infra/
    constants.py                # CDK reads medallion.yaml-aligned constants
    glue_job_factory.py         # reusable GlueJobFactory construct
    glue_jobs.py                # Silver job definitions (uses factory)
    hr_analytics_stack.py       # single stack orchestrator
  tests/
    unit/                       # ER rules, id stripping, aggregation fixtures
    fixtures/                   # small bronze samples
  pyproject.toml                # hr_common + phase2 package, wheel build
  requirements.txt, requirements-glue.txt
  data/bronze/, data/silver/    # gitignored
```

**Phase A migration:** `phase1_bronze/` → `phase1/`; move root `config/*.yaml` (generator) → `phase1/config/`; move `schemas/bronze_tables.yaml` → `phase1/schemas/`; gate with `python -m phase1.validate_bronze --config phase1/config/full.yaml`.

---

## Centralized configuration

`config/medallion.yaml` — shared by CDK and Glue job arguments:

```yaml
data_lake_bucket: hr-poc-bronze-{account}   # physical name unchanged (deployed)
prefixes:
  bronze: bronze
  silver: silver
  scripts: scripts/glue
  wheels: artifacts/wheels
  spark_ui_logs: spark-ui-logs
glue:
  database_name: hr_analytics
  workflow_name: hr-silver-workflow
  version: "4.0"
  defaults:
    max_retries: 1
    timeout_minutes: 120
    enable_metrics: true
    enable_continuous_logging: true
    enable_spark_ui: true
    job_bookmark_option: job-bookmark-enable
```

- `infra/constants.py` loads this at synth time
- `hr_common/config.py` loads same keys at runtime via Glue `--` args
- **No drift:** CDK passes bucket/prefix/DB values into every job's `default_arguments`

---

## S3 medallion layout

```text
s3://hr-poc-bronze-{account}/
  bronze/scale={scale}/...                    # existing
  silver/scale={scale}/
    employee_crosswalk/
    unmatched_records/
    dimensions/{table}/
    payroll_summary/pay_period_id={id}/
    payroll_summary_element/pay_period_id={id}/
    timecard_summary/pay_period_id={id}/
    meta/entity_resolution_metrics.json
  scripts/glue/{version}/                     # .py entrypoints only
  artifacts/wheels/{version}/                 # hr_common.whl, phase2.whl
  spark-ui-logs/                              # Glue Spark UI event logs
```

CDK lifecycle: IA transition on `silver/` after 90 days (mirror bronze pilot rule pattern).

---

## Silver table contract

`phase2/schemas/silver_tables.yaml` aligned with `schemas/gold_ontology.yaml`.

All Silver tables include metadata columns via `hr_common/metadata.py`:

- `processed_at` (UTC timestamp)
- `pipeline_version` (git SHA or package version)

| Table | Grain | Notes |
|-------|-------|-------|
| `employee_crosswalk` | 1/HR employee | `match_method`, `match_confidence` per source |
| `unmatched_records` | 1/unresolved key | `reason`, `affected_fact_rows` |
| `dimensions/*` | ontology Tier 1 + Tier 2 | canonical columns, Snappy Parquet |
| `payroll_summary` | employee × pay_period | partitioned by `pay_period_id` |
| `payroll_summary_element` | employee × period × element | for Phase 3 `INCLUDES_ELEMENT` |
| `timecard_summary` | employee × pay_period | partitioned by `pay_period_id` |

---

## Pipeline architecture

```mermaid
flowchart TB
  subgraph bronze [Bronze]
    HR[HR CSVs]
    KronosPunch[time_punch 521 parts]
    AdpTxn[payroll_txn 52 parts]
  end

  subgraph workflow [Glue Workflow]
    J1[entity_resolution]
    J2[dimensions]
    J3[payroll_summary]
    J4[timecard_summary]
  end

  subgraph silver [Silver]
    CW[crosswalk]
    DIMS[dimensions]
    PS[payroll_summary]
    TC[timecard_summary]
  end

  HR --> J1
  J1 --> CW
  HR --> J2 --> DIMS
  CW --> J3
  AdpTxn --> J3 --> PS
  CW --> J4
  KronosPunch --> J4
  DIMS --> J4 --> TC
```

**Workflow:** `entity_resolution` → (`dimensions` parallel `payroll_summary`) → `timecard_summary`

---

## Entity resolution (auditable rule engine)

`phase2/pipeline/entity_resolution.py` — ordered rules, not ad-hoc joins:

1. **GoldenRecordSpine** — HR `employee`; `employment_id = strip(HR- prefix)`
2. **XrefPositionalAlign** — `row_number()` join when xref count == employee count; `match_method=XREF_POSITIONAL` (synthetic-data rule; pluggable for real secondary keys later)
3. **SequentialIdParse** — `KRN-{n}` / `ADP-{n}` → `E{n+1:08d}`; `match_method=SEQUENTIAL_ID`
4. **Quarantine** — `KRN-WRONG-*`, `ADP-WRONG-*`, orphans → `unmatched_records`

**Enforced:** zero duplicate `employment_id`; source ID uniqueness; metrics JSON to `silver/.../meta/`. Bronze `meta/id_mismatch_manifest.csv` used **only** in `validate_silver.py` (not in Glue jobs).

---

## Transform logic (locked business rules)

### Dimensions

Invert `_HR_RENAMES` from `phase1/generator/source_exports.py`; strip `HR-` from FK columns.

### Payroll summary

- Partition-pruned read on `adp_pay_period_id`
- `gross_pay` = sum earnings; `net_pay` = sum all amounts
- Element breakdown in separate table

### Timecard summary (OT rule locked in runbook)

- Partition-pruned read on `punch_date` — **never** `toPandas()` / `collect()` on full dataset
- `total_hours`: IN/OUT pairs per day via window functions, summed per period
- **`overtime_hours`**: daily hours above 8h per employee-day, summed per pay period
- `exception_flag`: `bool_or(exception_code != '')` per period
- Bucket `punch_date` into `pay_period` via broadcast join on date range

### IO layer (bookmark-ready)

`phase2/pipeline/io/` uses Glue DynamicFrame/bookmark-compatible sources where applicable; supports full-batch override per job.

---

## CDK infrastructure (single stack, factory pattern)

Extends `infra/hr_analytics_stack.py` — no second stack. New files: `infra/constants.py`, `infra/glue_job_factory.py`, `infra/glue_jobs.py`.

### GlueJobFactory

Reusable construct applying **shared defaults** to every `CfnJob`; per-job overrides only where needed:

| Default (all jobs) | Value |
|--------------------|-------|
| Glue version | 4.0 |
| `--enable-metrics` | true |
| `--enable-continuous-cloudwatch-log` | true |
| `--enable-spark-ui` | true (logs to `spark-ui-logs/`) |
| `--job-bookmark-option` | `job-bookmark-enable` |
| `--additional-python-modules` | wheel from `artifacts/wheels/{version}/` |
| `--extra-py-files` | scripts from `scripts/glue/{version}/` |
| `max_retries` | 1 |
| `timeout` | 120 min (override on timecard job) |

**Per-job overrides** in `infra/glue_jobs.py`:

| Job | Workers | Type | Autoscale | Timeout |
|-----|---------|------|-----------|---------|
| `hr-silver-entity-resolution` | 2 | G.1X | no | 60 min |
| `hr-silver-dimensions` | 2 | G.1X | no | 60 min |
| `hr-silver-payroll-summary` | 5 | G.2X | no | 120 min |
| `hr-silver-timecard-summary` | 10 | G.2X | **yes** | 240 min |

Spark tuning on timecard job: `spark.sql.adaptive.enabled=true`; shuffle partitions scaled to workers.

### IAM — least privilege

**Two roles, prefix-scoped policies (no blanket `grant_read_write` on Glue role):**

| Role | Principal | S3 read | S3 write |
|------|-----------|---------|----------|
| `HrSilverGlueRole` | `glue.amazonaws.com` | `bronze/*`, `scripts/glue/*`, `artifacts/wheels/*` | `silver/*`, `spark-ui-logs/*` |
| `HrPocDataGeneratorRole` (existing) | account | `bronze/*` | `bronze/*` |

Glue catalog: `hr_analytics` DB + Silver table ARNs only. Attach `AWSGlueServiceRole` managed policy + inline prefix policies.

Deploy uploads scripts/wheels via `BucketDeployment` on `cdk deploy` — deploy principal is human/CI, not the Glue role.

### Observability

- **EventBridge + SNS**: Glue job `FAILED` / `TIMEOUT` / `STOPPED` → topic `hr-analytics-pipeline-alerts`
- **Glue Data Catalog**: `hr_analytics` database + external tables for key Silver paths (Athena debugging)
- **Workflow**: `hr-silver-workflow` with conditional triggers on job success

### CDK resource inventory (additions)

| Resource | CDK construct | Count |
|----------|---------------|-------|
| S3 lifecycle rule (`silver/`) | `bucket.add_lifecycle_rule` | 1 |
| Script deploy | `BucketDeployment` | 1 |
| Wheel deploy | `BucketDeployment` | 1 |
| IAM role `HrSilverGlueRole` | `iam.Role` | 1 |
| IAM inline policies | `iam.Policy` | 2–3 |
| Glue database `hr_analytics` | `glue.CfnDatabase` | 1 |
| Glue external tables | `glue.CfnTable` | 4–8 |
| Glue jobs | `glue.CfnJob` via factory | 4 |
| Glue workflow | `glue.CfnWorkflow` | 1 |
| Glue triggers | `glue.CfnTrigger` | 3–4 |
| SNS topic | `sns.Topic` | 1 |
| EventBridge rule | `events.Rule` | 1 |

### Stack outputs (new)

| Output | Value |
|--------|-------|
| `SilverPrefix` | `silver/` |
| `GlueDatabaseName` | `hr_analytics` |
| `SilverGlueRoleArn` | Glue execution role ARN |
| `SilverWorkflowName` | `hr-silver-workflow` |
| `PipelineAlertsTopicArn` | SNS topic ARN |
| `GlueScriptsPrefix` | `scripts/glue/{version}/` |

### Deploy sequence

```bash
pip wheel . -w dist/
cd infra
cdk diff HrAnalytics
cdk deploy HrAnalytics
aws glue start-workflow-run --name hr-silver-workflow --region us-west-2
```

---

## Testing strategy

`tests/unit/` with small fixtures (no 90M row tests):

| Test | Covers |
|------|--------|
| `test_ids.py` | HR- prefix strip, period ID mapping |
| `test_entity_resolution.py` | each rule in isolation + 10% mismatch scenario |
| `test_payroll_summary.py` | gross/net/element sums on fixture |
| `test_timecard_summary.py` | IN/OUT hours, daily OT > 8h rule |

Run: `pytest tests/` before Glue deploy.

---

## Validation (`phase2/validate_silver.py`)

| Check | Criteria |
|-------|----------|
| `crosswalk_unique` | 0 duplicate `employment_id` |
| `crosswalk_coverage` | rows == HR employee count |
| `match_rate_kronos/adp` | 85–95% |
| `summary_volume` | reconciles vs employees × periods |
| `summary_reconciliation` | 3 random periods vs Bronze aggregates |
| `fk_integrity` | valid employment + pay_period refs |
| `schema_compliance` | matches `silver_tables.yaml` |
| `metadata_present` | `processed_at`, `pipeline_version` non-null |

Outputs: `data/silver/scale={scale}/validation_report.json` + `phase2/docs/silver_validation_report.md`.

---

## Implementation phases (summary)

| Phase | Focus |
|-------|-------|
| **A** | Restructure + `medallion.yaml` + `hr_common/` |
| **B** | Silver schema + bookmark-ready IO |
| **C** | Entity resolution + dimensions + tests |
| **D** | Payroll aggregation |
| **E** | Timecard aggregation (critical path) |
| **F** | CDK factory + workflow + observability |
| **G** | Full-scale validation + runbook |

---

## Verification commands

```bash
# Phase A gate
python -m phase1.validate_bronze --config phase1/config/full.yaml

# Unit tests (Phase C+)
pytest tests/ -v

# Pilot local
python -m phase2.jobs.run_local --config phase2/config/pilot.yaml --steps all
python -m phase2.validate_silver --config phase2/config/pilot.yaml

# Full scale
cd infra && cdk deploy HrAnalytics
aws glue start-workflow-run --name hr-silver-workflow --region us-west-2
python -m phase2.validate_silver --config phase2/config/full.yaml
```

---

## Risks and mitigations

| Risk | Mitigation |
|------|------------|
| 91.7M punch OOM | Partition reads, no driver collect, G.2X autoscale, Spark UI for tuning |
| Config drift CDK vs Glue | Single `medallion.yaml` + shared constants |
| Glue job duplication | `GlueJobFactory` with shared defaults |
| Over-broad IAM | Prefix-scoped inline policies per role |
| Synthetic ER rules | Documented, pluggable rule engine; quarantine + metrics |
| Bookmark misuse | IO layer bookmark-ready; factory default enable; full-refresh documented |

**Execution preference:** Glue-first for full scale; local runner + pytest for pilot/dev only.

---

## Related documents

| Document | Path |
|----------|------|
| Phase 1 pilot validation | `docs/pilot_validation_report.md` |
| Gold ontology (Phase 2–3 contract) | `schemas/gold_ontology.yaml` |
| Full-scale Bronze validation | `data/bronze/scale=full/validation_report.json` |
| Infra deploy | `infra/README.md` |
