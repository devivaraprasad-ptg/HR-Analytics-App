from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def bronze_pilot_root() -> Path:
    path = REPO_ROOT / "data" / "bronze" / "scale=pilot"
    if not path.exists():
        pytest.skip("Pilot bronze data not available")
    return path


def test_bronze_pilot_validation_report_exists(bronze_pilot_root: Path):
    summary = bronze_pilot_root / "generation_summary.json"
    if not summary.exists():
        pytest.skip("No pilot generation summary")
    data = json.loads(summary.read_text(encoding="utf-8"))
    assert data["employee_count"] == 3000


def test_full_bronze_validation_passed():
    report_path = REPO_ROOT / "data" / "bronze" / "scale=full" / "validation_report.json"
    if not report_path.exists():
        pytest.skip("Full bronze validation report not available")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["passed"] is True
