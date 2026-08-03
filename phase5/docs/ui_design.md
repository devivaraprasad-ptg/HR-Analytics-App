# Phase 5 — Executive UI Design

## Audience

Higher executives (CHRO / COO / CFO) and HR department leads. Metrics are **aggregates only** — no individual salaries, no raw punches, no PII.

## Navigation

| Route | Purpose |
|-------|---------|
| `/` Overview | KPI tiles + Where to act + click-to-explain drivers + charts |
| `/workforce` | Headcount & vacancies |
| `/organization` | Structure & span of control |
| `/compensation` | Pay by grade & compression |
| `/payroll` | Pay periods & payroll health |
| `/time` | Overtime, exceptions, leave |
| `/talent` | Performance, skills, benefits, rehires (Tier 2) |
| `/ask` | GraphRAG Q&A with Cypher trail |
| `/reviews` | Vector search on review text (Phase 4a) |

## Overview layout

1. **KPI tiles** (8) — headcount, vacancies, gross pay, avg compensation, OT, exceptions, span overload, empty managers.
2. **Where to act** — Open vacancies / OT hotspot / Overloaded managers / Coverage gap (outcomes only; no dials as metrics).
3. **Why this month?** — click a month on Gross / People paid / OT charts → driver cards.
4. **Charts** — trends and breakdowns; OT departments use custom **Top N** (3–24).

See `metric_catalog.yaml` → `overview_kpis` and `period_drivers`.

Payroll tiles must show: *One pay period = one pay group; company total = sum across groups.*

## UX rules

1. One purpose per page / section.
2. Loading / error / empty states on every panel.
3. **One guiding question per section** (not a full Who/What/When/Where/Why grid).
4. Controls are not KPIs: span definition lives only on Organization (“Managers with more than N reports”); Overview uses company default **5**. Top N remains a chart control (3–24).
5. Explain curve moves with interactive driver cards, not alert pill chips.
6. Talent + Reviews show a banner when Tier 2 / embeddings are unavailable.
7. Ask AI chips come only from the metric catalog (suggestions only — answers always use GraphRAG).
8. Ask AI responses always show expandable Cypher + latency.
9. Prefer chip phrasings that match GraphRAG discriminators (active vs all employees; highest vs fewest).

## API

See Phase 5 plan — FastAPI under `phase5/api/`. Dashboard KPIs use fixed Cypher; Ask AI uses
`phase3.graphrag.pipeline.run_question` with guardrails and Cypher fidelity checks
(no hardcoded Ask Cypher answers). Reviews use Phase 4a vector search
(`POST /api/reviews/search`) when the index is ONLINE.

Key endpoints: `/api/metrics/overview?span_threshold=`, `/api/metrics/period-drivers?year=&month=`, `/api/metrics/organization?span_threshold=`.

## Out of scope

Auth/SSO, editing data, streaming, lakehouse raw facts in the UI.
