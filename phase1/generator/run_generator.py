from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from phase1.generator.config_loader import load_config
from phase1.generator.dimensions import generate_dimensions
from phase1.generator.facts_pandas import generate_facts_pandas
from phase1.generator.facts_spark import generate_facts_spark
from phase1.generator.source_exports import export_bronze_views


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Bronze synthetic HR data")
    parser.add_argument("--config", required=True, help="Path to pilot.yaml or full.yaml")
    parser.add_argument("--upload", action="store_true", help="Upload to S3 after generation")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing output")
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    t0 = time.time()
    print(f"Generating Bronze data: scale={cfg.scale}, employees={cfg.employee_count}")

    canonical_data = generate_dimensions(cfg)
    employees = canonical_data.tables["employee"]
    pay_periods = canonical_data.tables["pay_period"]
    pay_elements = canonical_data.tables["pay_element"]

    if cfg.use_spark_facts:
        facts = generate_facts_spark(cfg, employees, pay_periods, pay_elements)
    else:
        facts = generate_facts_pandas(cfg, employees, pay_periods, pay_elements)

    bronze, manifest = export_bronze_views(canonical_data.tables, facts, cfg)

    out_root = Path(cfg.output_dir) / f"scale={cfg.scale}"
    if out_root.exists() and not args.overwrite:
        print(f"Output exists: {out_root}. Use --overwrite to replace.")
        return 1
    out_root.mkdir(parents=True, exist_ok=True)

    meta_dir = out_root / "meta"
    meta_dir.mkdir(exist_ok=True)
    manifest.to_csv(meta_dir / "id_mismatch_manifest.csv", index=False)

    row_counts: dict[str, int] = {}
    for source_system, tables in bronze.items():
        base = out_root / f"source_system={source_system}"
        for table_name, df in tables.items():
            if df is None or df.empty:
                continue
            table_dir = base / table_name
            table_dir.mkdir(parents=True, exist_ok=True)
            key = f"{source_system}/{table_name}"
            row_counts[key] = len(df)
            if table_name in ("time_punch", "payroll_transaction"):
                if table_name == "time_punch" and "punch_date" in df.columns:
                    for punch_date, grp in df.groupby("punch_date"):
                        part = table_dir / f"punch_date={punch_date}"
                        part.mkdir(parents=True, exist_ok=True)
                        grp.drop(columns=["punch_date"]).to_parquet(part / "data.parquet", index=False)
                elif table_name == "payroll_transaction" and "adp_pay_period_id" in df.columns:
                    for pp_id, grp in df.groupby("adp_pay_period_id"):
                        part = table_dir / f"adp_pay_period_id={pp_id}"
                        part.mkdir(parents=True, exist_ok=True)
                        grp.to_parquet(part / "data.parquet", index=False)
            else:
                df.to_csv(table_dir / "data.csv", index=False)

    summary = {
        "scale": cfg.scale,
        "employee_count": cfg.employee_count,
        "elapsed_seconds": round(time.time() - t0, 2),
        "row_counts": row_counts,
        "output_dir": str(out_root),
    }
    with open(out_root / "generation_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(json.dumps(summary, indent=2))

    if args.upload:
        from phase1.s3.upload import upload_bronze

        upload_bronze(cfg, out_root, overwrite=args.overwrite)

    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
