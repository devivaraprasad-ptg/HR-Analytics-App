"""Export Silver/Bronze tables to neo4j-admin relationship CSV files."""

from __future__ import annotations

import pandas as pd

from hr_common.config import GoldRunConfig
from hr_common.paths import local_gold_import_root
from phase3.export.export_io import read_bronze_csv, read_silver_table, rel_csv_header, strip_columns
from phase3.mapping import load_node_mappings, load_relationship_mappings


def _build_kronos_schedule_edges(cfg: GoldRunConfig) -> pd.DataFrame:
    kronos = read_bronze_csv(cfg, "KRONOS", "schedule")
    crosswalk = read_silver_table(cfg, "employee_crosswalk")
    if kronos.empty or crosswalk.empty:
        return pd.DataFrame()

    merged = kronos.merge(
        crosswalk[["kronos_employee_id", "employment_id"]],
        on="kronos_employee_id",
        how="inner",
    )
    merged["schedule_id"] = merged["kronos_schedule_id"]
    return merged[["employment_id", "schedule_id"]].drop_duplicates()


def _prepare_relationship_df(cfg: GoldRunConfig, rel: dict, strip_list: list[str]) -> pd.DataFrame:
    source = rel["source"]
    if source == "bronze_kronos_schedule":
        return _build_kronos_schedule_edges(cfg)

    df = read_silver_table(cfg, source)
    if df.empty:
        return pd.DataFrame()

    df = strip_columns(df, strip_list)

    if join_spec := rel.get("join"):
        join_df = read_silver_table(cfg, join_spec["table"])
        if join_df.empty:
            return pd.DataFrame()
        on_cols = join_spec["join_on"]
        bring = join_spec["bring"]
        df = df.merge(join_df[on_cols + [bring]], on=on_cols, how="inner")
        rel = {**rel, "start_field": bring}

    filter_col = rel.get("filter_not_null")
    if filter_col and filter_col in df.columns:
        df = df[df[filter_col].notna() & (df[filter_col].astype(str).str.len() > 0)]

    start_col = rel["start_field"]
    end_col = rel["end_field"]
    if start_col not in df.columns or end_col not in df.columns:
        return pd.DataFrame()

    cols = [start_col, end_col]
    edge_props = rel.get("edge_properties") or {}
    for src_col in edge_props.values():
        if src_col in df.columns:
            cols.append(src_col)

    out = df[cols].drop_duplicates()
    return out.dropna(subset=[start_col, end_col])


def export_relationships(cfg: GoldRunConfig, tier: int = 2) -> dict[str, int]:
    node_spec = load_node_mappings()
    rel_spec = load_relationship_mappings()
    strip_list = node_spec.get("strip_columns", [])
    out_root = local_gold_import_root(cfg) / "rels"
    out_root.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}

    for rel in rel_spec["relationships"]:
        if rel["tier"] > tier:
            continue

        rel_type = rel["type"]
        suffix = rel.get("file_suffix", "")
        file_stem = f"{rel_type}_{suffix}" if suffix else rel_type

        df = _prepare_relationship_df(cfg, rel, strip_list)
        if df.empty:
            counts[file_stem] = 0
            continue

        edge_props = rel.get("edge_properties") or {}
        headers = rel_csv_header(rel["from_label"], rel["to_label"], edge_props or None)

        start_header = headers[0]
        end_header = headers[1]
        prop_headers = headers[2:-1]
        type_header = headers[-1]

        out = pd.DataFrame()
        out[start_header] = df[rel["start_field"]]
        out[end_header] = df[rel["end_field"]]
        for (canon, src_col), header in zip(edge_props.items(), prop_headers):
            if src_col in df.columns:
                out[header] = df[src_col]
        out[type_header] = rel_type

        path = out_root / f"{file_stem}.csv"
        out.to_csv(path, index=False)
        counts[file_stem] = len(out)

    return counts
