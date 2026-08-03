"""Fast, fixture-based tests for Silver pipeline business logic (pandas backend).

Builds a tiny synthetic Bronze layout in a temp dir so the ER/payroll/timecard
rules — including edge cases (orphan fact ids, overnight/missing-OUT punches,
negative-amount net pay) — are covered without the ~5 min pilot dataset.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from hr_common.config import SilverRunConfig
from phase2.pipeline import pandas_runner

SCALE = "test"


def _cfg(tmp_path: Path) -> SilverRunConfig:
    return SilverRunConfig(
        scale=SCALE,
        bronze_dir=str(tmp_path / "bronze"),
        silver_dir=str(tmp_path / "silver"),
        data_lake_bucket="unused",
        aws_region="us-west-2",
        bronze_prefix="bronze",
        silver_prefix="silver",
        pipeline_version="test",
        use_s3=False,
    )


def _write_csv(root: Path, source: str, table: str, df: pd.DataFrame) -> None:
    path = root / f"scale={SCALE}" / f"source_system={source}" / table
    path.mkdir(parents=True, exist_ok=True)
    df.to_csv(path / "data.csv", index=False)


def _write_parquet_dataset(root: Path, source: str, table: str, df: pd.DataFrame) -> None:
    path = root / f"scale={SCALE}" / f"source_system={source}" / table
    path.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path / "data.parquet", index=False)


def _write_dim(silver: Path, table: str, df: pd.DataFrame) -> None:
    path = silver / f"scale={SCALE}" / "dimensions" / table
    path.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path / "data.parquet", index=False)


ORPHAN_KRONOS_ID = "KRN-99999999"
ORPHAN_KRONOS_PUNCHES = 2


@pytest.fixture
def bronze(tmp_path: Path) -> SilverRunConfig:
    cfg = _cfg(tmp_path)
    bronze_root = Path(cfg.bronze_dir)

    # 3 employees; the third has an intentional WRONG Kronos id -> unresolved (null link).
    _write_csv(bronze_root, "HR", "employee", pd.DataFrame({
        "hr_employment_id": ["HR-E00000001", "HR-E00000002", "HR-E00000003"],
        "hr_person_id": ["HR-P1", "HR-P2", "HR-P3"],
    }))
    _write_csv(bronze_root, "KRONOS", "employee_xref", pd.DataFrame({
        "kronos_employee_id": ["KRN-00000000", "KRN-00000001", "KRN-WRONG-500"],
        "kronos_badge_id": ["BADGE-1", "BADGE-2", "BADGE-3"],
    }))
    _write_csv(bronze_root, "ADP", "employee_xref", pd.DataFrame({
        "adp_employee_id": ["ADP-00000000", "ADP-00000001", "ADP-00000002"],
        "adp_file_number": ["FN-1", "FN-2", "FN-3"],
    }))

    punches = pd.DataFrame([
        # E1: 9h then 8h with a LATE exception on day 2 -> 17h total, 1h OT, flagged.
        ("KRN-00000000", "2024-01-02T08:00:00", "IN", ""),
        ("KRN-00000000", "2024-01-02T17:00:00", "OUT", ""),
        ("KRN-00000000", "2024-01-03T09:00:00", "IN", "LATE"),
        ("KRN-00000000", "2024-01-03T17:00:00", "OUT", ""),
        # E2: missing OUT -> dropped from hours (edge case).
        ("KRN-00000001", "2024-01-02T08:00:00", "IN", ""),
        # Orphan id absent from xref -> orphan fact, excluded from timecard.
        (ORPHAN_KRONOS_ID, "2024-01-02T08:00:00", "IN", ""),
        (ORPHAN_KRONOS_ID, "2024-01-02T17:00:00", "OUT", ""),
    ], columns=["kronos_employee_id", "punch_timestamp", "punch_type", "exception_code"])
    _write_parquet_dataset(bronze_root, "KRONOS", "time_punch", punches)

    txns = pd.DataFrame([
        ("ADP-00000000", "PP000001", "BASE", 5000.0),
        ("ADP-00000000", "PP000001", "FED_TAX", -500.0),
        ("ADP-00000001", "PP000001", "BASE", 4000.0),
        ("ADP-00000001", "PP000001", "FED_TAX", -400.0),
        ("ADP-99999999", "PP000001", "BASE", 1000.0),  # orphan txn
    ], columns=["adp_employee_id", "adp_pay_period_id", "adp_pay_element_code", "amount"])
    _write_parquet_dataset(bronze_root, "ADP", "payroll_transaction", txns)

    _write_csv(bronze_root, "ADP", "pay_period", pd.DataFrame({
        "adp_pay_period_id": ["PP000001"],
        "start_date": ["2024-01-01"],
    }))

    silver_root = Path(cfg.silver_dir)
    _write_dim(silver_root, "pay_period", pd.DataFrame({
        "pay_period_id": ["PP000001"],
        "start_date": ["2024-01-01"],
        "end_date": ["2024-01-31"],
    }))
    _write_dim(silver_root, "pay_element", pd.DataFrame({
        "pay_element_code": ["BASE", "FED_TAX"],
        "category": ["earning", "tax"],
    }))
    return cfg


def _crosswalk(cfg: SilverRunConfig) -> pd.DataFrame:
    from hr_common.paths import silver_table_path

    return pd.read_parquet(Path(silver_table_path(cfg, "employee_crosswalk")) / "data.parquet")


def _summary(cfg: SilverRunConfig, table: str) -> pd.DataFrame:
    from hr_common.paths import silver_table_path

    return pd.read_parquet(Path(silver_table_path(cfg, table)) / "data.parquet")


def test_entity_resolution_crosswalk_and_orphans(bronze: SilverRunConfig):
    pandas_runner.run_entity_resolution_pandas(bronze)
    crosswalk = _crosswalk(bronze)

    assert len(crosswalk) == 3
    assert crosswalk["employment_id"].is_unique

    # E1 has a well-formed KRN id -> resolved to its real source id.
    e1 = crosswalk[crosswalk["employment_id"] == "E00000001"].iloc[0]
    assert e1["kronos_match_method"] == "SEQUENTIAL_ID"
    assert e1["kronos_employee_id"] == "KRN-00000000"
    # E3's WRONG Kronos id decodes to no ordinal -> unresolved with a null link.
    e3 = crosswalk[crosswalk["employment_id"] == "E00000003"].iloc[0]
    assert e3["kronos_match_method"] == "UNRESOLVED"
    assert pd.isna(e3["kronos_employee_id"])
    assert e3["adp_match_method"] == "SEQUENTIAL_ID"

    unmatched = _summary(bronze, "unmatched_records")
    kronos_orphan = unmatched[unmatched["source_employee_id"] == ORPHAN_KRONOS_ID]
    assert len(kronos_orphan) == 1
    assert int(kronos_orphan.iloc[0]["affected_fact_rows"]) == ORPHAN_KRONOS_PUNCHES


def test_entity_resolution_metrics(bronze: SilverRunConfig):
    import json

    from hr_common.paths import local_silver_scale_root

    pandas_runner.run_entity_resolution_pandas(bronze)
    metrics = json.loads(
        (local_silver_scale_root(bronze) / "meta" / "entity_resolution_metrics.json").read_text()
    )
    assert metrics["crosswalk_count"] == metrics["hr_employee_count"] == 3
    assert metrics["kronos_unresolved_ids"] == 1
    assert metrics["adp_unresolved_ids"] == 0
    assert metrics["kronos_orphan_fact_rows"] == ORPHAN_KRONOS_PUNCHES


def test_timecard_hours_overtime_and_exception(bronze: SilverRunConfig):
    pandas_runner.run_entity_resolution_pandas(bronze)
    pandas_runner.run_timecard_summary_pandas(bronze)
    timecard = _summary(bronze, "timecard_summary")

    e1 = timecard[timecard["employment_id"] == "E00000001"].iloc[0]
    assert e1["total_hours"] == 17.0
    assert e1["overtime_hours"] == 1.0
    assert bool(e1["exception_flag"]) is True

    # Missing-OUT employee and orphan id contribute no timecard rows.
    assert "E00000002" not in set(timecard["employment_id"])


def test_payroll_gross_net_sign(bronze: SilverRunConfig):
    pandas_runner.run_entity_resolution_pandas(bronze)
    pandas_runner.run_payroll_summary_pandas(bronze)
    payroll = _summary(bronze, "payroll_summary")

    e1 = payroll[payroll["employment_id"] == "E00000001"].iloc[0]
    assert e1["gross_pay"] == 5000.0
    assert e1["net_pay"] == 4500.0  # 5000 earning + (-500) tax

    elements = _summary(bronze, "payroll_summary_element")
    e1_codes = set(elements[elements["employment_id"] == "E00000001"]["pay_element_code"])
    assert e1_codes == {"BASE", "FED_TAX"}


def test_payroll_rejects_non_numeric_amount(bronze: SilverRunConfig):
    from hr_common.paths import bronze_source_path

    txn_dir = Path(bronze_source_path(bronze, "ADP", "payroll_transaction"))
    bad = pd.read_parquet(txn_dir / "data.parquet")
    bad["amount"] = bad["amount"].astype(str)
    bad.loc[0, "amount"] = "not-a-number"
    bad.to_parquet(txn_dir / "data.parquet", index=False)

    pandas_runner.run_entity_resolution_pandas(bronze)
    with pytest.raises(ValueError, match="non-numeric"):
        pandas_runner.run_payroll_summary_pandas(bronze)
