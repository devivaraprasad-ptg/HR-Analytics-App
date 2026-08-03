from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass
class GeneratorConfig:
    scale: str
    employee_count: int
    years_of_history: int
    pay_frequency: str
    seed: int
    mismatch_rate: float
    rehire_rate: float
    assignments_per_employee_min: int
    assignments_per_employee_max: int
    use_spark_facts: bool
    output_dir: str
    bronze_bucket: str
    aws_region: str

    @property
    def periods_per_year(self) -> int:
        return {"weekly": 52, "biweekly": 26, "monthly": 12}[self.pay_frequency]

    @property
    def total_pay_periods(self) -> int:
        return self.periods_per_year * self.years_of_history


def load_config(path: str | Path) -> GeneratorConfig:
    with open(path, encoding="utf-8") as f:
        raw: dict[str, Any] = yaml.safe_load(f)
    return GeneratorConfig(**raw)
