"""Orchestrate full Gold CSV export from Silver."""

from __future__ import annotations

from hr_common.config import GoldRunConfig
from phase3.export.export_nodes import export_nodes, write_manifest
from phase3.export.export_relationships import export_relationships


def run_export(cfg: GoldRunConfig, tier: int = 2) -> dict:
    from hr_common.paths import local_gold_import_root

    root = local_gold_import_root(cfg)
    nodes_dir = root / "nodes"
    rels_dir = root / "rels"
    if nodes_dir.exists():
        for f in nodes_dir.glob("*.csv"):
            f.unlink()
    if rels_dir.exists():
        for f in rels_dir.glob("*.csv"):
            f.unlink()

    node_counts = export_nodes(cfg, tier=tier)
    rel_counts = export_relationships(cfg, tier=tier)
    manifest_path = write_manifest(cfg, node_counts, rel_counts)
    return {
        "scale": cfg.scale,
        "tier": tier,
        "nodes": node_counts,
        "relationships": rel_counts,
        "manifest": str(manifest_path),
    }
