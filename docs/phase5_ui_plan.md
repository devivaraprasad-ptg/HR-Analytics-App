# Phase 5 — Executive HR Analytics UI

React + Vite + TypeScript front end with FastAPI backend for executive KPIs, GraphRAG Ask AI, and vector review search.

## Run locally

```bash
# Backend (from hr_project/HR)
pip install -r requirements-gold.txt
pip install -r phase5/requirements.txt
pip install -e .
export NEO4J_URI=bolt://localhost:7687
export NEO4J_USER=neo4j
export NEO4J_PASSWORD=...
uvicorn phase5.api.main:app --reload --port 8000

# Frontend
cd phase5/web
npm install
npm run dev
```

Open http://localhost:5173 (Vite proxies `/api` to port 8000).

## Screens

Overview · Workforce · Organization · Compensation · Payroll · Time · Talent · Ask AI · Reviews

## Docs

- [phase5/docs/ui_design.md](../phase5/docs/ui_design.md)
- [phase5/docs/metric_catalog.yaml](../phase5/docs/metric_catalog.yaml)
- [phase5/docs/runbook.md](../phase5/docs/runbook.md)
