from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from hr_common.config import load_silver_config, silver_config_from_dict
from phase2.pipeline.pandas_runner import PANDAS_HANDLERS
from phase2.validate_silver import validate

REPO_ROOT = Path(__file__).resolve().parents[2]
PILOT_BRONZE = REPO_ROOT / "data" / "bronze" / "scale=pilot"
PILOT_CONFIG = REPO_ROOT / "phase2" / "config" / "pilot.yaml"


def _write_temp_config(tmp_path: Path, silver_dir: Path) -> Path:
    base = yaml.safe_load(PILOT_CONFIG.read_text(encoding="utf-8"))
    base["silver_dir"] = str(silver_dir)
    config_path = tmp_path / "pilot_test.yaml"
    config_path.write_text(yaml.dump(base), encoding="utf-8")
    return config_path


@pytest.mark.skipif(not PILOT_BRONZE.exists(), reason="pilot bronze data required")
def test_pilot_silver_pandas_pipeline(tmp_path: Path):
    silver_dir = tmp_path / "silver"
    cfg = load_silver_config(PILOT_CONFIG)
    cfg.silver_dir = str(silver_dir)

    for step in ("entity_resolution", "dimensions", "payroll_summary", "timecard_summary"):
        PANDAS_HANDLERS[step](cfg)

    crosswalk_path = silver_dir / "scale=pilot" / "employee_crosswalk" / "data.parquet"
    assert crosswalk_path.exists()

    metrics_path = silver_dir / "scale=pilot" / "meta" / "entity_resolution_metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    assert metrics["crosswalk_count"] == metrics["hr_employee_count"]
    assert metrics["kronos_orphan_fact_rows"] >= 0

    config_path = _write_temp_config(tmp_path, silver_dir)
    report = validate(str(config_path))
    assert report["passed"] is True


def test_silver_config_roundtrip():
    cfg = silver_config_from_dict({"scale": "pilot", "bronze_dir": "data/bronze", "silver_dir": "data/silver"})
    assert cfg.scale == "pilot"
    assert not cfg.use_s3
