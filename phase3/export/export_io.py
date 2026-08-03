"""Read Silver/Bronze tables for Gold export."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from hr_common.config import GoldRunConfig
from hr_common.paths import local_bronze_scale_root, local_silver_scale_root


def read_silver_table(cfg: GoldRunConfig, source: str) -> pd.DataFrame:
    """Read a Silver table. source is e.g. 'dimensions/person' or 'payroll_summary'."""
    root = local_silver_scale_root(cfg)
    if "/" in source:
        part, table = source.split("/", 1)
        path = root / part / table
    else:
        path = root / source
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_parquet(str(path))
    except (FileNotFoundError, ValueError, OSError):
        return pd.DataFrame()


def read_bronze_csv(cfg: GoldRunConfig, source_system: str, table: str) -> pd.DataFrame:
    path = local_bronze_scale_root(cfg) / f"source_system={source_system}" / table / "data.csv"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def strip_columns(df: pd.DataFrame, strip_list: list[str]) -> pd.DataFrame:
    drop = [c for c in strip_list if c in df.columns]
    return df.drop(columns=drop, errors="ignore")


_DATE_SUFFIXES = ("_date", "hire_date", "termination_date", "pay_date", "effective_start", "effective_end")
_FLOAT_SUFFIXES = ("_pay", "_salary", "_hours", "amount", "min_salary", "max_salary", "base_salary", "hours")
_BOOL_COLUMNS = {"exception_flag", "taxable_flag", "is_current"}
_NEO4J_TRUE = frozenset({"true", "1", "yes", "t"})


def neo4j_boolean_value(value: object) -> str:
    """Format a value for neo4j-admin :boolean columns (lowercase true/false only)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if isinstance(value, str):
        return "true" if value.strip().lower() in _NEO4J_TRUE else "false"
    return "true" if bool(value) else "false"


def format_neo4j_boolean_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Rewrite :boolean header columns to neo4j-admin-compatible literals."""
    out = df.copy()
    for col in out.columns:
        if col.endswith(":boolean"):
            out[col] = out[col].map(neo4j_boolean_value)
    return out


def neo4j_property_header(col: str, label: str) -> str:
    if col == label or col.endswith("_id") and col.replace("_id", "") in label.lower():
        pass
    if any(col.endswith(s) or col == s for s in _DATE_SUFFIXES):
        return f"{col}:date"
    if col in _BOOL_COLUMNS:
        return f"{col}:boolean"
    if any(col.endswith(s) or col == s for s in _FLOAT_SUFFIXES):
        return f"{col}:float"
    if col.endswith("_id") or col.endswith("_code"):
        return col
    return col


def node_csv_header(id_field: str, label: str, properties: list[str]) -> list[str]:
    headers: list[str] = []
    for prop in properties:
        if prop == id_field:
            headers.append(f"{prop}:ID({label})")
        else:
            headers.append(neo4j_property_header(prop, label))
    headers.append(":LABEL")
    return headers


def rel_csv_header(
    start_label: str,
    end_label: str,
    edge_properties: dict[str, str] | None = None,
) -> list[str]:
    headers = [f":START_ID({start_label})", f":END_ID({end_label})"]
    if edge_properties:
        for canon, _src in edge_properties.items():
            suffix = ":date" if "date" in canon or canon.endswith("_start") or canon.endswith("_end") else ""
            if canon == "amount":
                suffix = ":float"
            headers.append(f"{canon}{suffix}")
    headers.append(":TYPE")
    return headers
