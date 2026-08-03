"""CLI: export full-scale Gold import CSVs."""

from __future__ import annotations

import argparse
import json
import sys

from hr_common.config import load_gold_config
from phase3.export.run_export import run_export


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export full-scale Gold import CSVs from Silver")
    parser.add_argument("--config", default="phase2/config/full.yaml")
    parser.add_argument("--tier", type=int, default=2)
    args = parser.parse_args(argv)

    cfg = load_gold_config(args.config)
    result = run_export(cfg, tier=args.tier)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
