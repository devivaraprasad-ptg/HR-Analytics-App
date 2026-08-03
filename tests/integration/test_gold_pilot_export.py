"""Integration tests for pilot Gold export quality."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from hr_common.config import load_gold_config
from phase3.export.export_io import read_silver_table
from phase3.export.run_export import run_export

REPO_ROOT = Path(__file__).resolve().parents[2]
PILOT_CONFIG = REPO_ROOT / "phase2/config/pilot.yaml"
GOLD_ROOT = REPO_ROOT / "data/gold_import/scale=pilot"
SILVER_ROOT = REPO_ROOT / "data/silver/scale=pilot"
STRIP_FORBIDDEN = {"processed_at", "pipeline_version", "kronos_match_method", "adp_match_method"}


@pytest.fixture(scope="module")
def tier1_export():
    if not SILVER_ROOT.exists():
        pytest.skip("Silver pilot output required")
    cfg = load_gold_config(PILOT_CONFIG)
    return run_export(cfg, tier=1)


def _csv_row_count(path: Path) -> int:
    return len(pd.read_csv(path))


def test_tier1_export_excludes_tier2_nodes(tier1_export):
    assert tier1_export["nodes"].get("PerformanceReview", 0) == 0
    assert tier1_export["nodes"].get("Goal", 0) == 0
    assert tier1_export["nodes"].get("Skill", 0) == 0
    assert tier1_export["relationships"].get("REVIEWED_IN", 0) == 0


def test_employee_count_matches_silver(tier1_export):
    cfg = load_gold_config(PILOT_CONFIG)
    silver_employees = read_silver_table(cfg, "dimensions/employee")
    assert tier1_export["nodes"]["Employee"] == len(silver_employees.drop_duplicates("employment_id"))


def test_payroll_summary_count_matches_silver(tier1_export):
    cfg = load_gold_config(PILOT_CONFIG)
    silver_ps = read_silver_table(cfg, "payroll_summary")
    assert tier1_export["nodes"]["PayrollSummary"] == len(silver_ps.drop_duplicates("summary_id"))


def test_includes_element_count_matches_silver_join(tier1_export):
    cfg = load_gold_config(PILOT_CONFIG)
    elements = read_silver_table(cfg, "payroll_summary_element")
    summaries = read_silver_table(cfg, "payroll_summary")
    joined = elements.merge(
        summaries[["employment_id", "pay_period_id", "summary_id"]],
        on=["employment_id", "pay_period_id"],
    )
    assert tier1_export["relationships"]["INCLUDES_ELEMENT"] == len(joined.drop_duplicates())


def test_assigned_schedule_bounded_by_kronos_schedule(tier1_export):
    cfg = load_gold_config(PILOT_CONFIG)
    from hr_common.paths import local_bronze_scale_root

    kronos_path = local_bronze_scale_root(cfg) / "source_system=KRONOS/schedule/data.csv"
    kronos = pd.read_csv(kronos_path)
    assert tier1_export["relationships"]["ASSIGNED_SCHEDULE"] <= len(kronos)


def test_manifest_row_counts_match_csv_files(tier1_export):
    manifest = json.loads(Path(tier1_export["manifest"]).read_text(encoding="utf-8"))
    for label, expected in manifest["nodes"].items():
        csv_path = GOLD_ROOT / "nodes" / f"{label}.csv"
        if expected == 0:
            assert not csv_path.exists() or _csv_row_count(csv_path) == 0
        else:
            assert csv_path.exists()
            assert _csv_row_count(csv_path) == expected


def test_node_csvs_have_no_lineage_columns(tier1_export):
    for csv_path in (GOLD_ROOT / "nodes").glob("*.csv"):
        header = csv_path.read_text(encoding="utf-8").splitlines()[0]
        for forbidden in STRIP_FORBIDDEN:
            assert forbidden not in header, f"{forbidden} leaked into {csv_path.name}"


def test_employee_csv_no_duplicate_keys(tier1_export):
    df = pd.read_csv(GOLD_ROOT / "nodes/Employee.csv")
    id_col = "employment_id:ID(Employee)"
    assert df[id_col].duplicated().sum() == 0


def test_includes_element_rel_has_amount_column(tier1_export):
    header = (GOLD_ROOT / "rels/INCLUDES_ELEMENT.csv").read_text(encoding="utf-8").splitlines()[0]
    assert "amount:float" in header
    assert ":TYPE" in header
