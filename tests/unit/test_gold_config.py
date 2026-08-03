"""Unit tests for GoldRunConfig."""

from __future__ import annotations

from pathlib import Path

from hr_common.config import load_gold_config

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_gold_import_local_path():
    cfg = load_gold_config(REPO_ROOT / "phase2/config/pilot.yaml")
    assert cfg.scale == "pilot"
    assert "scale=pilot" in cfg.gold_import_root
    assert cfg.gold_import_prefix == "gold_import"
