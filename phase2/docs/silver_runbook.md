# Phase 2 — Silver Runbook

## Pipeline steps

1. `entity_resolution` — HR golden record + Kronos/ADP xref crosswalk
2. `dimensions` — conform HR Bronze to canonical Silver dimensions
3. `payroll_summary` — aggregate ADP transactions per employee × pay period
4. `timecard_summary` — aggregate Kronos punches per employee × pay period

## Business rules

- **Overtime:** daily hours above 8h per employee-day, summed into pay period `overtime_hours`
- **Gross pay:** sum of earning-category transaction amounts
- **Net pay:** sum of all transaction amounts (earnings + deductions + taxes)

## Local execution (pilot)

```bash
pip install -r requirements-glue.txt
python -m phase2.jobs.run_local --config phase2/config/pilot.yaml --steps all
python -m phase2.validate_silver --config phase2/config/pilot.yaml
```

## AWS Glue (full scale)

```bash
pip wheel . -w dist/
cd infra && cdk deploy HrAnalytics
aws glue start-workflow-run --name hr-silver-workflow --region us-west-2
python -m phase2.validate_silver --config phase2/config/full.yaml
```

## Worker sizing (starting point)

| Job | Workers | Type | Notes |
|-----|---------|------|-------|
| entity_resolution | 2 | G.1X | ~93K rows |
| dimensions | 2 | G.1X | small CSVs |
| payroll_summary | 5 | G.2X | ~4M transactions |
| timecard_summary | 10 | G.2X | ~92M punches, autoscaling on |

Tune using Spark UI logs at `s3://{bucket}/spark-ui-logs/`.

## Data Catalog

Silver tables are registered in the `hr_analytics` Glue database with typed columns. The
partitioned summary tables use **partition projection** (`projection.pay_period_id.type=injected`),
so no crawler or `MSCK REPAIR` is needed — but Athena queries against `silver_payroll_summary`
and `silver_timecard_summary` **must include a `pay_period_id` predicate**. Spark reads via the
S3 path discover partitions directly and are unaffected.

## Semantics & encryption notes

- **Full refresh:** jobs write with `overwrite` and `partitionOverwriteMode=dynamic`; Glue job
  bookmarks are disabled so every run reprocesses all Bronze.
- **`unmatched_records`:** source ids that appear in fact rows (punches/transactions) but resolve
  to no `employment_id`; `affected_fact_rows` is the count of impacted fact rows.
- **Encryption:** Glue jobs run under security configuration `hr-silver-security-config` (S3 SSE-S3
  for output + Spark UI logs). SNS alerts topic is encrypted with the AWS-managed `alias/aws/sns` key.

## Alarms

Glue job failures publish to SNS topic `hr-analytics-pipeline-alerts`. Add a subscription
(email/SQS/Lambda) after deploy if notifications are needed.

## Troubleshooting

| Symptom | Action |
|---------|--------|
| Driver OOM on timecard | Increase G.2X workers; confirm partition reads (no `collect()`) |
| Crosswalk count mismatch | Verify Bronze HR employee and xref row counts match |
| Zero payroll rows | Check `adp_pay_period_id` mapping to HR `pay_period` start dates |
