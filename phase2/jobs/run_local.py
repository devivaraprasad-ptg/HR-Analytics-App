from __future__ import annotations

import argparse
import sys

from hr_common.config import load_silver_config
from hr_common.spark import create_spark_session
from phase2.pipeline.conform_dimensions import run_conform_dimensions
from phase2.pipeline.entity_resolution import run_entity_resolution
from phase2.pipeline.pandas_runner import PANDAS_HANDLERS
from phase2.pipeline.payroll_summary import run_payroll_summary
from phase2.pipeline.timecard_summary import run_timecard_summary

STEP_HANDLERS = {
    "entity_resolution": run_entity_resolution,
    "dimensions": run_conform_dimensions,
    "payroll_summary": run_payroll_summary,
    "timecard_summary": run_timecard_summary,
}

ALL_STEPS = [
    "entity_resolution",
    "dimensions",
    "payroll_summary",
    "timecard_summary",
]


def run_steps(config_path: str, steps: list[str], local: bool = True, backend: str = "auto") -> None:
    cfg = load_silver_config(config_path)
    use_pandas = backend == "pandas"
    spark = None
    if backend in ("auto", "spark"):
        try:
            spark = create_spark_session("hr-silver-local", local=local)
        except Exception as exc:
            if backend == "spark":
                raise
            print(f"PySpark unavailable ({exc}); falling back to pandas backend.")
            use_pandas = True

    try:
        for step in steps:
            if step not in STEP_HANDLERS:
                raise ValueError(f"Unknown step: {step}. Choose from {ALL_STEPS}")
            print(f"Running step: {step}")
            if use_pandas:
                PANDAS_HANDLERS[step](cfg)
            else:
                STEP_HANDLERS[step](spark, cfg)
            print(f"  completed: {step}")
    finally:
        if spark is not None:
            spark.stop()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Silver pipeline locally (PySpark)")
    parser.add_argument("--config", required=True, help="Path to phase2/config/pilot.yaml or full.yaml")
    parser.add_argument(
        "--steps",
        default="all",
        help="Comma-separated steps or 'all' (default: all)",
    )
    parser.add_argument(
        "--backend",
        choices=["auto", "spark", "pandas"],
        default="auto",
        help="Execution backend (default: auto — spark if Java available, else pandas)",
    )
    args = parser.parse_args(argv)
    steps = ALL_STEPS if args.steps == "all" else [s.strip() for s in args.steps.split(",")]
    run_steps(args.config, steps, local=True, backend=args.backend)
    print("Silver pipeline complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
