# Silver Validation Report — Pilot

- **Scale:** pilot (3,000 employees)
- **Backend:** pandas (local; PySpark requires Java)
- **Status:** passed

## Commands

```bash
python -m phase2.jobs.run_local --config phase2/config/pilot.yaml --steps all --backend pandas
python -m phase2.validate_silver --config phase2/config/pilot.yaml
```

## Output

`data/silver/scale=pilot/validation_report.json`

## Full scale

Run via AWS Glue after `cdk deploy HrAnalytics`:

```bash
aws glue start-workflow-run --name hr-silver-workflow --region us-west-2
python -m phase2.validate_silver --config phase2/config/full.yaml
```
