"""Load Phase 3 mapping YAML specs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

MAPPING_DIR = Path(__file__).resolve().parent


def load_node_mappings() -> dict[str, Any]:
    with open(MAPPING_DIR / "node_mappings.yaml", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def load_relationship_mappings() -> dict[str, Any]:
    with open(MAPPING_DIR / "relationship_mappings.yaml", encoding="utf-8") as handle:
        return yaml.safe_load(handle)
