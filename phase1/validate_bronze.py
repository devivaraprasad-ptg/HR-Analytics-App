from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import yaml

from phase1.generator.config_loader import load_config
from phase1.generator.dimensions import _SKILL_CATEGORIES


def _skill_base_name(skill_name: str) -> str:
    return skill_name.rsplit(" L", 1)[0] if " L" in skill_name else skill_name


def _load_bronze_tables(root: Path) -> dict[str, dict[str, pd.DataFrame]]:
    data: dict[str, dict[str, pd.DataFrame]] = {}
    for source_dir in root.glob("source_system=*"):
        source = source_dir.name.split("=", 1)[1]
        data[source] = {}
        for table_dir in source_dir.iterdir():
            if not table_dir.is_dir():
                continue
            name = table_dir.name
            csv_path = table_dir / "data.csv"
            if csv_path.exists():
                data[source][name] = pd.read_csv(csv_path)
                continue
            parts = list(table_dir.glob("**/*.parquet"))
            if parts:
                data[source][name] = pd.concat([pd.read_parquet(p) for p in parts], ignore_index=True)
    return data


def _expected_counts(cfg) -> dict[str, tuple[int, int]]:
    """Min/max row count ranges with ±10% tolerance where noted."""
    ec = cfg.employee_count
    periods = cfg.total_pay_periods
    # ponytail: pay periods rotate across pay groups (~3); txn count is per-group not ec*periods
    pg_factor = 3
    txn_lo = int(ec * (periods / pg_factor) * 2 * 0.9)
    txn_hi = int(ec * (periods / pg_factor) * 8 * 1.1)
    return {
        "HR/person": (int(ec * 0.95), int(ec * 1.1)),
        "HR/employee": (int(ec * 0.98), int(ec * 1.15)),
        "HR/assignment": (int(ec * 1.8), int(ec * 3.5)),
        "KRONOS/time_punch": (int(ec * 200), int(ec * 1500)),
        "ADP/payroll_transaction": (txn_lo, txn_hi),
    }


def validate(cfg_path: str) -> dict:
    cfg = load_config(cfg_path)
    root = Path(cfg.output_dir) / f"scale={cfg.scale}"
    if not root.exists():
        raise FileNotFoundError(f"Bronze output not found: {root}. Run run_generator first.")

    schema_path = Path(__file__).resolve().parent / "schemas" / "bronze_tables.yaml"
    with open(schema_path, encoding="utf-8") as f:
        schema = yaml.safe_load(f)

    tables = _load_bronze_tables(root)
    results: list[dict] = []
    passed = True

    # Row counts
    summary_path = root / "generation_summary.json"
    row_counts = {}
    if summary_path.exists():
        with open(summary_path, encoding="utf-8") as f:
            row_counts = json.load(f).get("row_counts", {})

    for key, (lo, hi) in _expected_counts(cfg).items():
        count = row_counts.get(key, 0)
        ok = lo <= count <= hi
        results.append({"check": f"row_count:{key}", "ok": ok, "count": count, "expected": [lo, hi]})
        passed = passed and ok

    # HR FK: assignments reference employees
    if "HR" in tables and "assignment" in tables["HR"] and "employee" in tables["HR"]:
        assign = tables["HR"]["assignment"]
        emp = set(tables["HR"]["employee"]["hr_employment_id"])
        orphans = assign[~assign["hr_employment_id"].isin(emp)]
        ok = len(orphans) == 0
        results.append({"check": "hr_assignment_fk", "ok": ok, "orphans": len(orphans)})
        passed = passed and ok

    # Schema columns for HR CSV tables
    hr_schema = schema.get("hr", {}).get("tables", {})
    for table, cols in hr_schema.items():
        if table not in tables.get("HR", {}):
            continue
        df = tables["HR"][table]
        missing = [c for c in cols if c not in df.columns]
        ok = len(missing) == 0
        results.append({"check": f"schema:HR/{table}", "ok": ok, "missing": missing})
        passed = passed and ok

    # Skill categories match skill name (not random)
    if "skill" in tables.get("HR", {}):
        skills_df = tables["HR"]["skill"]
        wrong = skills_df[
            skills_df.apply(
                lambda row: _SKILL_CATEGORIES.get(_skill_base_name(row["skill_name"]), row["category"])
                != row["category"],
                axis=1,
            )
        ]
        ok = len(wrong) == 0
        results.append({"check": "skill_category", "ok": ok, "mismatches": len(wrong)})
        passed = passed and ok

    # Mismatch rate ~10%
    manifest_path = root / "meta" / "id_mismatch_manifest.csv"
    if manifest_path.exists():
        manifest = pd.read_csv(manifest_path)
        n_emp = len(tables.get("HR", {}).get("employee", []))
        for src in ("KRONOS", "ADP"):
            m = manifest[manifest["source_system"] == src]
            rate = len(m) / n_emp if n_emp else 0
            ok = 0.05 <= rate <= 0.15
            results.append({"check": f"mismatch_rate:{src}", "ok": ok, "rate": round(rate, 3)})
            passed = passed and ok

    # Partition layout
    punch_parts = list((root / "source_system=KRONOS" / "time_punch").glob("punch_date=*"))
    ok = len(punch_parts) > 0
    results.append({"check": "partition:time_punch", "ok": ok, "partitions": len(punch_parts)})
    passed = passed and ok

    report = {"scale": cfg.scale, "passed": passed, "checks": results}
    report_path = root / "validation_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Bronze output")
    parser.add_argument("--config", required=True)
    args = parser.parse_args(argv)
    report = validate(args.config)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
