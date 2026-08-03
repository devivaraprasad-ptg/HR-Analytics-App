"""Tests for validate_gold offline (no Neo4j) path."""

from __future__ import annotations

from pathlib import Path

import pytest

from phase3.validate_gold import validate

REPO_ROOT = Path(__file__).resolve().parents[2]
PILOT_CONFIG = REPO_ROOT / "phase2/config/pilot.yaml"


@pytest.mark.skipif(
    not (REPO_ROOT / "data/gold_import/scale=pilot/meta/export_manifest.json").exists(),
    reason="Gold pilot export manifest required",
)
def test_validate_offline_passes_with_manifest():
    report = validate(str(PILOT_CONFIG), tier=1, skip_neo4j=True)
    assert report["passed"] is True
    check_names = {c["check"] for c in report["checks"]}
    assert "manifest_nonempty" in check_names
    assert "pay_element_catalog_size" in check_names
    neo4j_check = next(c for c in report["checks"] if c["check"] == "neo4j_connectivity")
    assert neo4j_check.get("skipped") is True


def test_validate_fails_without_manifest(tmp_path, monkeypatch):
    missing_config = tmp_path / "pilot.yaml"
    missing_config.write_text(
        "scale: pilot\nbronze_dir: data/bronze\nsilver_dir: data/silver\ngold_import_dir: "
        f"{tmp_path / 'empty_gold'}\n",
        encoding="utf-8",
    )
    with pytest.raises(FileNotFoundError, match="Export manifest not found"):
        validate(str(missing_config), tier=1, skip_neo4j=True)
