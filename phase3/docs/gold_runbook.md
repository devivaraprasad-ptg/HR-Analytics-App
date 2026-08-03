# Phase 3 — Gold Runbook

## Hosting decision

**Self-hosted Neo4j 5.x on EC2** with offline `neo4j-admin database import` (locked for this POC).

## EC2 sizing (starting point)

| Scale | Employees | Approx nodes | Suggested instance |
|-------|-----------|--------------|-------------------|
| pilot | 3K | ~250K | r6i.xlarge (32 GB RAM) |
| full | 93K | ~10–12M | r6i.4xlarge or larger |

Consult Neo4j sizing calculator before full-scale import.

## Pilot export (local)

```bash
python -m phase2.jobs.run_local --config phase2/config/pilot.yaml --steps all
python -m phase2.validate_silver --config phase2/config/pilot.yaml
python -m phase3.jobs.run_export_pilot
python -m phase3.export.schema_ddl
```

Output: `data/gold_import/scale=pilot/`

## Pilot load (EC2)

```bash
# On EC2 — sync from S3 or copy local export
aws s3 sync s3://hr-poc-bronze-{account}/gold_import/scale=pilot/ /import/staging/

cypher-shell -f phase3/load/constraints.cypher
bash phase3/load/bulk_import.sh --scale pilot --import-dir /import/staging
sudo systemctl start neo4j
```

## Validation

```bash
export NEO4J_URI=bolt://localhost:7687
export NEO4J_USER=neo4j
export NEO4J_PASSWORD=...
python -m phase3.validate_gold --config phase2/config/pilot.yaml --tier 1
```

Offline manifest checks only (no Neo4j):

```bash
python -m phase3.validate_gold --config phase2/config/pilot.yaml --tier 1 --skip-neo4j
```

## Full scale

```bash
aws glue start-workflow-run --name hr-silver-workflow --region us-west-2
python -m phase2.validate_silver --config phase2/config/full.yaml
python -m phase3.jobs.run_export_full
bash phase3/load/bulk_import.sh --scale full
python -m phase3.validate_gold --config phase2/config/full.yaml --tier 1
```

## Pilot export metrics (reference)

See `data/gold_import/scale=pilot/meta/export_manifest.json` after export.

- ~3090 Employee nodes
- ~48K PayrollSummary nodes
- ~145K TimecardSummary nodes
- ASSIGNED_SCHEDULE edges: one per Kronos schedule row (~2763 at pilot)
