"""Unit tests for Phase 3 Gold export."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from hr_common.config import load_gold_config
from phase3.export.export_io import strip_columns
from phase3.export.run_export import run_export
from phase3.mapping import load_node_mappings, load_relationship_mappings


REPO_ROOT = Path(__file__).resolve().parents[2]
STRIP_COLS = load_node_mappings()["strip_columns"]


def test_strip_list_removes_lineage_columns():
    df = pd.DataFrame({
        "employment_id": ["E1"],
        "processed_at": ["2026-01-01"],
        "pipeline_version": ["v1"],
        "kronos_match_method": ["X"],
    })
    out = strip_columns(df, STRIP_COLS)
    assert "processed_at" not in out.columns
    assert "pipeline_version" not in out.columns
    assert "kronos_match_method" not in out.columns
    assert "employment_id" in out.columns


def test_reports_to_edge_properties_in_mapping():
    rels = load_relationship_mappings()["relationships"]
    reports = next(r for r in rels if r["type"] == "REPORTS_TO")
    assert reports["edge_properties"]["effective_start"] == "effective_start_date"
    assert reports["edge_properties"]["effective_end"] == "effective_end_date"


def test_includes_element_is_relationship_not_node():
    nodes = {n["label"] for n in load_node_mappings()["nodes"]}
    assert "PayrollSummaryElement" not in nodes
    rels = load_relationship_mappings()["relationships"]
    assert any(r["type"] == "INCLUDES_ELEMENT" for r in rels)


@pytest.mark.skipif(
    not (REPO_ROOT / "data/silver/scale=pilot").exists(),
    reason="Silver pilot output required",
)
def test_pilot_export_produces_manifest_and_csvs():
    cfg = load_gold_config(REPO_ROOT / "phase2/config/pilot.yaml")
    result = run_export(cfg, tier=1)
    manifest = Path(result["manifest"])
    assert manifest.exists()
    nodes_dir = REPO_ROOT / "data/gold_import/scale=pilot/nodes"
    assert (nodes_dir / "Employee.csv").exists()
    rels_dir = REPO_ROOT / "data/gold_import/scale=pilot/rels"
    assert (rels_dir / "REPORTS_TO.csv").exists()
    headers = (rels_dir / "REPORTS_TO.csv").read_text(encoding="utf-8").splitlines()[0]
    assert "effective_start:date" in headers
    assert "effective_end:date" in headers
    assert "processed_at" not in headers
    pay_elements = result["nodes"]["PayElement"]
    assert pay_elements <= 50
