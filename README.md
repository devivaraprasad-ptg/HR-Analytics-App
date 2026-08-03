# HR Analytics — Medallion Data Pipeline

Synthetic HR / Kronos / ADP analytics platform: Bronze (Phase 1), Silver ETL (Phase 2), Gold graph load (Phase 3), vector search + GraphRAG (Phase 4), and executive UI (Phase 5).

## Documentation

| Document | Description |
|----------|-------------|
| [docs/phase3_execution_plan.md](docs/phase3_execution_plan.md) | Phase 3 Gold + GraphRAG execution plan |
| [docs/phase5_ui_plan.md](docs/phase5_ui_plan.md) | Phase 5 executive React UI + FastAPI |
| [phase3/docs/gold_runbook.md](phase3/docs/gold_runbook.md) | Gold export, EC2 Neo4j load, validation |
| [phase3/docs/graphrag_runbook.md](phase3/docs/graphrag_runbook.md) | GraphRAG regression and Bedrock setup |
| [phase4a/docs/vector_runbook.md](phase4a/docs/vector_runbook.md) | Phase 4a Bedrock embeddings + Neo4j vector search |
| [phase4b/README.md](phase4b/README.md) | Phase 4b GraphRAG import path (re-exports phase3) |
| [docs/remaining_work.md](docs/remaining_work.md) | Pilot vs full-scale remaining checklist |
| [docs/phase2_silver_pipeline_plan.md](docs/phase2_silver_pipeline_plan.md) | Phase 2 architecture and implementation plan |
| [phase2/docs/silver_runbook.md](phase2/docs/silver_runbook.md) | Silver pipeline operations |
| [phase1/docs/pilot_validation_report.md](phase1/docs/pilot_validation_report.md) | Phase 1 pilot validation |

## Prerequisites

- Python 3.10+
- Java 11+ (PySpark / Glue)
- AWS CLI (S3 upload, CDK deploy)

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-glue.txt
pip install -e .
```

## Phase 1 — Bronze

```bash
python -m phase1.generator.run_generator --config phase1/config/pilot.yaml --overwrite
python -m phase1.validate_bronze --config phase1/config/pilot.yaml

python -m phase1.generator.run_generator --config phase1/config/full.yaml --overwrite
python -m phase1.validate_bronze --config phase1/config/full.yaml
```

## Phase 2 — Silver (local pilot)

```bash
python -m phase2.jobs.run_local --config phase2/config/pilot.yaml --steps all
python -m phase2.validate_silver --config phase2/config/pilot.yaml
```

## Phase 2 — Silver (AWS Glue full scale)

```bash
pip wheel . -w dist/
cd infra
pip install -r requirements.txt
pip install -e ..
cdk deploy HrAnalytics
aws glue start-workflow-run --name hr-silver-workflow --region us-west-2
python -m phase2.validate_silver --config phase2/config/full.yaml
```

The same `HrAnalytics` stack also provisions an **EC2 Docker host** (Neo4j + Phase 5 FastAPI). Configure under `ec2:` in `config/medallion.yaml`. See [infra/README.md](infra/README.md).

## Phase 3 — Gold (local export + EC2 load)

```bash
pip install -r requirements-gold.txt
pip install -e .

# Export pilot import CSVs from Silver
python -m phase3.jobs.run_export_pilot
python -m phase3.export.schema_ddl

# On EC2 after bulk import
python -m phase3.validate_gold --config phase2/config/pilot.yaml --tier 1
python -m phase3.graphrag.run_regression --scale pilot --tier 1 --dry-run
```

See [phase3/docs/gold_runbook.md](phase3/docs/gold_runbook.md) and [docs/phase3_execution_plan.md](docs/phase3_execution_plan.md).

## Phase 4 — Vector search (4a) + GraphRAG (4b)

```powershell
# After Neo4j has Tier 1 Gold, load reviews from Silver and embed:
$env:NEO4J_PASSWORD="change-me-local"
python -m phase4a.run_embed --config phase2/config/pilot.yaml
python -m phase4a.status
```

GraphRAG Ask AI uses `phase3.graphrag` (also importable as `phase4b`).  
See [phase4a/docs/vector_runbook.md](phase4a/docs/vector_runbook.md).

## Phase 5 — Executive UI (React + FastAPI)

### Option A — Docker (Neo4j + FastAPI together)

After Gold is loaded once (`phase3/load/load_local_docker.ps1`), run:

```powershell
docker rm -f hr-neo4j-pilot
copy docker\.env.example docker\.env
docker compose -f docker/docker-compose.yml --env-file docker/.env up -d --build
```

API: http://localhost:8001/api/health · Neo4j: http://localhost:7474  
See [docker/README.md](docker/README.md) (also covers AWS EC2).

### Option B — Local Python API

```bash
pip install -r requirements-gold.txt
pip install -r phase5/requirements.txt
pip install -e .

# Terminal 1 — API (Neo4j required for metrics)
set NEO4J_URI=bolt://localhost:7687
set NEO4J_USER=neo4j
set NEO4J_PASSWORD=your-password
python -m phase5.start_api

# Terminal 2 — UI
cd phase5/web
npm install
npm run dev
```

Open http://localhost:5173. Screens: Overview, Workforce, Organization, Compensation, Payroll, Time, Talent, Ask AI, Reviews.

See [docs/phase5_ui_plan.md](docs/phase5_ui_plan.md) and [phase5/docs/ui_design.md](phase5/docs/ui_design.md).

## Tests

```bash
pytest tests/ -v
```

## Project structure

```text
config/medallion.yaml    shared lake + Glue configuration
phase1/                  Bronze generator, validation, upload
phase2/                  Silver PySpark pipeline + Glue jobs
phase3/                  Gold export, Neo4j load, GraphRAG implementation
phase4a/                 Vector search (Bedrock embeddings + Neo4j index)
phase4b/                 GraphRAG re-export (canonical code in phase3/graphrag)
phase5/                  Executive React UI + FastAPI metrics/Ask AI
hr_common/               shared config, paths, schema maps
schemas/gold_ontology.yaml
infra/                   single CDK stack (S3, Glue, IAM, alarms)
tests/
data/bronze/, data/silver/, data/gold_import/
```
