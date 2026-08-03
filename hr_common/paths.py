from __future__ import annotations

from pathlib import Path

from hr_common.config import GoldRunConfig, SilverRunConfig


def bronze_scale_root(cfg: SilverRunConfig) -> str:
    return cfg.bronze_root


def silver_scale_root(cfg: SilverRunConfig) -> str:
    return cfg.silver_root


def bronze_source_path(cfg: SilverRunConfig, source_system: str, table: str) -> str:
    return cfg.bronze_table_uri(source_system, table)


def silver_table_path(cfg: SilverRunConfig, table: str) -> str:
    return cfg.silver_table_uri(table)


def silver_dimensions_path(cfg: SilverRunConfig, table: str) -> str:
    return cfg.silver_dimension_uri(table)


def bronze_hr_csv_uri(cfg: SilverRunConfig, table: str) -> str:
    return f"{cfg.bronze_table_uri('HR', table)}/data.csv"


def bronze_source_csv_uri(cfg: SilverRunConfig, source: str, table: str) -> str:
    return f"{cfg.bronze_table_uri(source, table)}/data.csv"


def local_bronze_scale_root(cfg: SilverRunConfig) -> Path:
    return Path(cfg.bronze_dir) / f"scale={cfg.scale}"


def local_silver_scale_root(cfg: SilverRunConfig) -> Path:
    return Path(cfg.silver_dir) / f"scale={cfg.scale}"


def local_gold_import_root(cfg: GoldRunConfig) -> Path:
    return Path(cfg.gold_import_dir) / f"scale={cfg.scale}"
