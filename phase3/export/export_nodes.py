"""Export Silver tables to neo4j-admin node CSV files."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from hr_common.config import GoldRunConfig, utc_now_iso
from hr_common.paths import local_gold_import_root
from phase3.export.export_io import (
    format_neo4j_boolean_columns,
    node_csv_header,
    read_silver_table,
    strip_columns,
)
from phase3.mapping import load_node_mappings


def export_nodes(cfg: GoldRunConfig, tier: int = 2) -> dict[str, int]:
    spec = load_node_mappings()
    strip_list = spec.get("strip_columns", [])
    out_root = local_gold_import_root(cfg) / "nodes"
    out_root.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}

    for node in spec["nodes"]:
        if node["tier"] > tier:
            continue
        label = node["label"]
        df = read_silver_table(cfg, node["source"])
        if df.empty:
            counts[label] = 0
            continue

        props = [p for p in node["properties"] if p in df.columns]
        id_field = node["id_field"]
        if id_field not in props:
            props.insert(0, id_field)

        df = strip_columns(df, strip_list)
        df = df[props].drop_duplicates(subset=[id_field])
        df = df.dropna(subset=[id_field])

        headers = node_csv_header(id_field, label, props)
        out_df = df.copy()
        out_df.columns = headers[:-1]
        out_df[":LABEL"] = label
        out_df = format_neo4j_boolean_columns(out_df)

        path = out_root / f"{label}.csv"
        out_df.to_csv(path, index=False)
        counts[label] = len(out_df)

    return counts


def write_manifest(cfg: GoldRunConfig, node_counts: dict[str, int], rel_counts: dict[str, int]) -> Path:
    meta_dir = local_gold_import_root(cfg) / "meta"
    meta_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "scale": cfg.scale,
        "exported_at": utc_now_iso(),
        "loaded_at_hint": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "nodes": node_counts,
        "relationships": rel_counts,
    }
    path = meta_dir / "export_manifest.json"
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return path
