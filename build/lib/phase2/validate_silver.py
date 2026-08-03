from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import yaml

from hr_common.config import load_silver_config
from hr_common.paths import local_bronze_scale_root, local_silver_scale_root, silver_dimensions_path, silver_table_path

REPO_ROOT = Path(__file__).resolve().parents[1]
SILVER_SCHEMA_PATH = REPO_ROOT / "phase2" / "schemas" / "silver_tables.yaml"


def _read_parquet_table(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    # Read the directory as one dataset so Hive-style partition columns written by
    # Spark (e.g. pay_period_id=PP.../) are reconstructed from the path. Reading each
    # file individually would drop them, since Spark stores partition values in the
    # path rather than the file. Works for the pandas backend's flat data.parquet too.
    try:
        return pd.read_parquet(str(path))
    except (FileNotFoundError, ValueError):
        return pd.DataFrame()


def _json_safe(value):
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if hasattr(value, "item"):
        return value.item()
    return value


def _check_schema_columns(df: pd.DataFrame, expected: list[str], label: str) -> tuple[bool, dict]:
    if df.empty:
        return False, {"check": label, "ok": False, "reason": "empty_table"}
    missing = [col for col in expected if col not in df.columns]
    ok = not missing
    return ok, {"check": label, "ok": ok, "missing_columns": missing}


def validate(config_path: str) -> dict:
    cfg = load_silver_config(config_path)
    root = local_silver_scale_root(cfg)
    if not root.exists():
        raise FileNotFoundError(f"Silver output not found: {root}. Run the Silver pipeline first.")

    with open(SILVER_SCHEMA_PATH, encoding="utf-8") as handle:
        schema = yaml.safe_load(handle)

    results: list[dict] = []
    passed = True

    def record(result: dict) -> None:
        nonlocal passed
        results.append(result)
        if not result.get("ok", False):
            passed = False

    bronze_root = local_bronze_scale_root(cfg)
    hr_employees = pd.read_csv(bronze_root / "source_system=HR" / "employee" / "data.csv")
    hr_employee_count = len(hr_employees)

    crosswalk = _read_parquet_table(Path(silver_table_path(cfg, "employee_crosswalk")))
    payroll = _read_parquet_table(Path(silver_table_path(cfg, "payroll_summary")))
    timecard = _read_parquet_table(Path(silver_table_path(cfg, "timecard_summary")))

    dup = int(crosswalk["employment_id"].duplicated().sum()) if not crosswalk.empty else hr_employee_count
    record({"check": "crosswalk_unique", "ok": dup == 0, "duplicates": dup})

    cw_count = len(crosswalk)
    record({
        "check": "crosswalk_coverage",
        "ok": cw_count == hr_employee_count,
        "count": cw_count,
        "expected": hr_employee_count,
    })

    if not crosswalk.empty:
        # Unresolved = employees whose WRONG/garbage source id decoded to no ordinal, so
        # the crosswalk link is null. Expect ~10% per the generator's mismatch rate.
        unresolved_k = int(crosswalk["kronos_employee_id"].isna().sum())
        unresolved_a = int(crosswalk["adp_employee_id"].isna().sum())
        for src, unresolved in (("kronos", unresolved_k), ("adp", unresolved_a)):
            rate = unresolved / hr_employee_count if hr_employee_count else 0
            record({"check": f"unresolved_rate:{src}", "ok": 0.05 <= rate <= 0.15, "rate": round(rate, 3)})

    for table_name in ("employee_crosswalk", "unmatched_records", "payroll_summary", "payroll_summary_element", "timecard_summary"):
        expected_cols = schema["tables"].get(table_name, [])
        if not expected_cols:
            continue
        df = _read_parquet_table(Path(silver_table_path(cfg, table_name)))
        if table_name == "unmatched_records" and df.empty:
            record({"check": f"schema:{table_name}", "ok": True, "note": "no_unmatched_xrefs"})
            continue
        ok, result = _check_schema_columns(df, expected_cols, f"schema:{table_name}")
        record(result)

    for col in schema.get("metadata_columns", []):
        for table in ("employee_crosswalk", "payroll_summary", "timecard_summary"):
            df = _read_parquet_table(Path(silver_table_path(cfg, table)))
            if df.empty:
                continue
            ok = bool(col in df.columns and df[col].notna().all())
            record({"check": f"metadata:{table}.{col}", "ok": ok})

    if not crosswalk.empty and not payroll.empty:
        orphan_payroll = int((~payroll["employment_id"].isin(crosswalk["employment_id"])).sum())
        record({"check": "fk:payroll_summary.employment_id", "ok": orphan_payroll == 0, "orphans": orphan_payroll})

    if not crosswalk.empty and not timecard.empty:
        orphan_timecard = int((~timecard["employment_id"].isin(crosswalk["employment_id"])).sum())
        record({"check": "fk:timecard_summary.employment_id", "ok": orphan_timecard == 0, "orphans": orphan_timecard})

    if not payroll.empty:
        payroll_dups = int(payroll.duplicated(subset=["employment_id", "pay_period_id"]).sum())
        record({
            "check": "unique:payroll_summary",
            "ok": payroll_dups == 0,
            "duplicates": payroll_dups,
        })

    if not timecard.empty:
        timecard_dups = int(timecard.duplicated(subset=["employment_id", "pay_period_id"]).sum())
        record({
            "check": "unique:timecard_summary",
            "ok": timecard_dups == 0,
            "duplicates": timecard_dups,
        })

    metrics_path = root / "meta" / "entity_resolution_metrics.json"
    if metrics_path.exists():
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        for key in ("kronos_orphan_fact_rows", "adp_orphan_fact_rows"):
            if key in metrics:
                record({
                    "check": f"orphans:{key}",
                    "ok": metrics[key] >= 0,
                    "value": metrics[key],
                })
        for key in ("kronos_effective_match_rate", "adp_effective_match_rate"):
            if key in metrics:
                record({
                    "check": f"effective_match:{key}",
                    "ok": 0.0 <= metrics[key] <= 1.0,
                    "value": metrics[key],
                })

    manifest_path = bronze_root / "meta" / "id_mismatch_manifest.csv"
    if manifest_path.exists() and not crosswalk.empty:
        manifest = pd.read_csv(manifest_path)
        for src in ("KRONOS", "ADP"):
            # Every WRONG id in the manifest maps to exactly one employee that now resolves
            # to a null (unresolved) link, so the counts must reconcile 1:1.
            expected_wrong = len(manifest[manifest["source_system"] == src])
            col = "kronos_employee_id" if src == "KRONOS" else "adp_employee_id"
            actual_unresolved = int(crosswalk[col].isna().sum())
            record({
                "check": f"manifest_reconcile:{src}",
                "ok": expected_wrong == actual_unresolved,
                "expected": expected_wrong,
                "actual": actual_unresolved,
            })

    for table in ("payroll_summary", "timecard_summary"):
        df = _read_parquet_table(Path(silver_table_path(cfg, table)))
        record({"check": f"row_count:{table}", "ok": len(df) > 0, "count": len(df)})

    report = _json_safe({"scale": cfg.scale, "passed": bool(passed), "checks": results})
    out_path = root / "validation_report.json"
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Silver pipeline output")
    parser.add_argument("--config", required=True)
    args = parser.parse_args(argv)
    report = validate(args.config)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
