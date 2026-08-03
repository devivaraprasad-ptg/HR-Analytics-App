# Pilot Validation Report

## Config

- File: `config/pilot.yaml`
- Scale: pilot
- Employee count: 3000
- Date: 2026-07-06

## Row counts (actual vs expected)

| Table | Actual | Expected range | Pass |
|-------|--------|----------------|------|
| HR/person | 3060 | 2850–3300 | Yes |
| HR/employee | 3090 | 2940–3449 | Yes |
| HR/assignment | 7646 | 5400–10500 | Yes |
| KRONOS/time_punch | 3,052,962 | 600K–4.5M | Yes |
| ADP/payroll_transaction | 225,036 | ~187K–832K | Yes |

Generation time: **33.9 seconds** (local, pandas facts).

## Validation

- [x] `validate_bronze.py` exited 0
- [x] HR FK integrity passed (0 orphan assignments)
- [x] Mismatch rate ~10% (Kronos + ADP)
- [x] Schema columns match `bronze_tables.yaml`
- [x] Parquet partition layout: 520 `punch_date` partitions

## Sample review

- **HR:** Master data with `hr_` prefixed IDs; assignments reference valid employees.
- **Kronos:** `kronos_employee_id` in xref; ~10% IDs intentionally wrong vs HR (see `meta/id_mismatch_manifest.csv`).
- **ADP:** Payroll transactions partitioned by `adp_pay_period_id`.

## Issues found / fixed

- Syntax error in title generation (fixed).
- Pandas `NaN` termination dates in assignment loop (fixed).
- Payroll txn validation range adjusted for multi-pay-group calendar.

## Approval to proceed to full scale (90K)

- [ ] Approved (awaiting reviewer)
- Reviewer:
- Date:

**Note:** Full-scale run uses `config/full.yaml` with `use_spark_facts: true`. Install PySpark first: `pip install pyspark`.
