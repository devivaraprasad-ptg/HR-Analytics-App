from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from hr_common.config import SilverRunConfig, utc_now_iso
from hr_common.ids import adp_ordinal, kronos_ordinal, strip_hr_prefix
from hr_common.paths import (
    bronze_hr_csv_uri,
    bronze_source_csv_uri,
    bronze_source_path,
    local_silver_scale_root,
    silver_dimensions_path,
    silver_table_path,
)
from hr_common.schema_maps import HR_BRONZE_RENAMES, HR_DIMENSION_TABLES

DAILY_REGULAR_HOURS = 8.0


def _local_path(uri: str) -> Path:
    return Path(uri)


def _read_hr(cfg: SilverRunConfig, table: str) -> pd.DataFrame:
    return pd.read_csv(_local_path(bronze_hr_csv_uri(cfg, table)))


def _read_csv(cfg: SilverRunConfig, source: str, table: str) -> pd.DataFrame:
    return pd.read_csv(_local_path(bronze_source_csv_uri(cfg, source, table)))


def _read_parquet(cfg: SilverRunConfig, source: str, table: str) -> pd.DataFrame:
    path = _local_path(bronze_source_path(cfg, source, table))
    parts = list(path.rglob("*.parquet"))
    if not parts:
        return pd.DataFrame()
    return pd.concat([pd.read_parquet(p) for p in parts], ignore_index=True)


def _write_parquet(df: pd.DataFrame, uri: str) -> None:
    path = _local_path(uri)
    path.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path / "data.parquet", index=False)


def _metadata(cfg: SilverRunConfig) -> dict[str, str]:
    return {"processed_at": utc_now_iso(), "pipeline_version": cfg.pipeline_version}


REASON_FACT_ID_UNRESOLVED = "fact_id_not_in_crosswalk"


def _unmatched_fact_rows(
    facts: pd.DataFrame,
    source_id_col: str,
    matched_ids: set,
    source_system: str,
    meta: dict[str, str],
) -> list[dict]:
    """Source ids present in fact rows but resolving to no employment_id."""
    if facts.empty:
        return []
    counts = facts.groupby(source_id_col).size()
    return [
        {
            "source_system": source_system,
            "source_employee_id": sid,
            "reason": REASON_FACT_ID_UNRESOLVED,
            "affected_fact_rows": int(count),
            **meta,
        }
        for sid, count in counts.items()
        if sid not in matched_ids
    ]


def _ordinal_lookup(xref: pd.DataFrame, id_col: str, decode, keep_cols: list[str]) -> pd.DataFrame:
    """Xref rows keyed by decoded ordinal; WRONG/garbage ids (ordinal None) are dropped."""
    out = xref.assign(_ordinal=xref[id_col].map(decode))
    out = out[out["_ordinal"].notna()].copy()
    out["_ordinal"] = out["_ordinal"].astype(int)
    return out[["_ordinal", *keep_cols]]


def _build_crosswalk(hr: pd.DataFrame, kronos: pd.DataFrame, adp: pd.DataFrame) -> pd.DataFrame:
    """Resolve HR->Kronos/ADP by decoding the source-id ordinal (see Spark counterpart)."""
    employees = hr.sort_values("hr_employment_id").reset_index(drop=True)
    employees = pd.DataFrame({
        "_ordinal": range(len(employees)),
        "employment_id": employees["hr_employment_id"].map(strip_hr_prefix),
        "hr_employment_id": employees["hr_employment_id"],
    })
    kronos_lk = _ordinal_lookup(kronos, "kronos_employee_id", kronos_ordinal, ["kronos_employee_id", "kronos_badge_id"])
    adp_lk = _ordinal_lookup(adp, "adp_employee_id", adp_ordinal, ["adp_employee_id", "adp_file_number"])

    crosswalk = employees.merge(kronos_lk, on="_ordinal", how="left").merge(adp_lk, on="_ordinal", how="left")
    crosswalk = crosswalk.drop(columns="_ordinal")

    for source_id_col, method_col, confidence_col in (
        ("kronos_employee_id", "kronos_match_method", "kronos_match_confidence"),
        ("adp_employee_id", "adp_match_method", "adp_match_confidence"),
    ):
        resolved = crosswalk[source_id_col].notna()
        crosswalk[method_col] = resolved.map({True: "SEQUENTIAL_ID", False: "UNRESOLVED"})
        crosswalk[confidence_col] = resolved.map({True: 1.0, False: 0.0})
    return crosswalk


def run_entity_resolution_pandas(cfg: SilverRunConfig) -> pd.DataFrame:
    hr = _read_hr(cfg, "employee")
    kronos = _read_csv(cfg, "KRONOS", "employee_xref")
    adp = _read_csv(cfg, "ADP", "employee_xref")

    if len(hr) != len(kronos) or len(hr) != len(adp):
        raise ValueError(
            f"Xref row count mismatch: HR={len(hr)}, KRONOS={len(kronos)}, ADP={len(adp)}"
        )

    crosswalk = _build_crosswalk(hr, kronos, adp)

    meta = _metadata(cfg)
    for key, val in meta.items():
        crosswalk[key] = val
    _write_parquet(crosswalk, silver_table_path(cfg, "employee_crosswalk"))

    matched_kronos = set(crosswalk["kronos_employee_id"])
    matched_adp = set(crosswalk["adp_employee_id"])
    kronos_facts = _read_parquet(cfg, "KRONOS", "time_punch")
    adp_facts = _read_parquet(cfg, "ADP", "payroll_transaction")

    unmatched_rows: list[dict] = []
    unmatched_rows += _unmatched_fact_rows(kronos_facts, "kronos_employee_id", matched_kronos, "KRONOS", meta)
    unmatched_rows += _unmatched_fact_rows(adp_facts, "adp_employee_id", matched_adp, "ADP", meta)
    if unmatched_rows:
        _write_parquet(pd.DataFrame(unmatched_rows), silver_table_path(cfg, "unmatched_records"))
    else:
        _write_parquet(
            pd.DataFrame(columns=[
                "source_system", "source_employee_id", "reason", "affected_fact_rows",
                "processed_at", "pipeline_version",
            ]),
            silver_table_path(cfg, "unmatched_records"),
        )

    kronos_orphans = int(
        kronos_facts[~kronos_facts["kronos_employee_id"].isin(matched_kronos)].shape[0]
        if not kronos_facts.empty
        else 0
    )
    adp_orphans = int(
        adp_facts[~adp_facts["adp_employee_id"].isin(matched_adp)].shape[0]
        if not adp_facts.empty
        else 0
    )
    unresolved_kronos = int(crosswalk["kronos_employee_id"].isna().sum())
    unresolved_adp = int(crosswalk["adp_employee_id"].isna().sum())
    k_total = max(len(kronos_facts), 1)
    a_total = max(len(adp_facts), 1)

    metrics = {
        "hr_employee_count": len(hr),
        "crosswalk_count": len(crosswalk),
        "kronos_unresolved_ids": unresolved_kronos,
        "adp_unresolved_ids": unresolved_adp,
        "kronos_orphan_fact_rows": kronos_orphans,
        "adp_orphan_fact_rows": adp_orphans,
        "kronos_effective_match_rate": round(1 - kronos_orphans / k_total, 4),
        "adp_effective_match_rate": round(1 - adp_orphans / a_total, 4),
    }
    meta_dir = local_silver_scale_root(cfg) / "meta"
    meta_dir.mkdir(parents=True, exist_ok=True)
    (meta_dir / "entity_resolution_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return crosswalk


def run_conform_dimensions_pandas(cfg: SilverRunConfig) -> None:
    for table in HR_DIMENSION_TABLES:
        df = _read_hr(cfg, table)
        mapping = {bronze: canon for canon, bronze in HR_BRONZE_RENAMES.get(table, {}).items()}
        df = df.rename(columns=mapping)
        for col in df.columns:
            if "employment_id" in col or col in ("person_id", "hr_person_id"):
                df[col] = df[col].map(strip_hr_prefix)
        meta = _metadata(cfg)
        for key, val in meta.items():
            df[key] = val
        _write_parquet(df, silver_dimensions_path(cfg, table))


def run_payroll_summary_pandas(cfg: SilverRunConfig) -> None:
    crosswalk = pd.read_parquet(_local_path(silver_table_path(cfg, "employee_crosswalk")) / "data.parquet")
    txns = _read_parquet(cfg, "ADP", "payroll_transaction")
    adp_pp = _read_csv(cfg, "ADP", "pay_period")
    hr_pp = pd.read_parquet(_local_path(silver_dimensions_path(cfg, "pay_period")) / "data.parquet")
    elements = pd.read_parquet(_local_path(silver_dimensions_path(cfg, "pay_element")) / "data.parquet")

    adp_pp = adp_pp.assign(period_start=pd.to_datetime(adp_pp["start_date"]).dt.date)
    hr_pp = hr_pp.assign(period_start=pd.to_datetime(hr_pp["start_date"]).dt.date)
    period_map = adp_pp.merge(hr_pp[["pay_period_id", "period_start"]], on="period_start")[
        ["adp_pay_period_id", "pay_period_id"]
    ].drop_duplicates("adp_pay_period_id")
    if period_map.empty:
        raise ValueError("ADP-to-HR pay period map is empty: no start_date overlap")

    txns = txns.assign(amount=pd.to_numeric(txns["amount"], errors="coerce"))
    if txns["amount"].isna().any():
        raise ValueError("payroll transactions contain non-numeric amounts")

    enriched = txns.merge(crosswalk[["employment_id", "adp_employee_id"]], on="adp_employee_id")
    enriched = enriched.merge(period_map, on="adp_pay_period_id")
    enriched = enriched.merge(
        elements[["pay_element_code", "category"]].rename(columns={"category": "element_category"}),
        left_on="adp_pay_element_code",
        right_on="pay_element_code",
        how="left",
    )
    enriched["element_category"] = enriched["element_category"].fillna("unknown")

    element_df = (
        enriched.groupby(["employment_id", "pay_period_id", "adp_pay_element_code", "element_category"], as_index=False)
        .agg(amount=("amount", lambda s: round(s.sum(), 2)))
        .rename(columns={"adp_pay_element_code": "pay_element_code"})
    )
    meta = _metadata(cfg)
    for key, val in meta.items():
        element_df[key] = val
    _write_parquet(element_df, silver_table_path(cfg, "payroll_summary_element"))

    gross = (
        enriched[enriched["element_category"] == "earning"]
        .groupby(["employment_id", "pay_period_id"])["amount"]
        .sum()
        .round(2)
    )
    # net_pay sums all amounts; deductions/taxes are stored negative in Bronze.
    net = enriched.groupby(["employment_id", "pay_period_id"])["amount"].sum().round(2)
    summary = gross.reset_index(name="gross_pay").merge(
        net.reset_index(name="net_pay"), on=["employment_id", "pay_period_id"]
    )
    summary["summary_id"] = "PS-" + summary["employment_id"] + "-" + summary["pay_period_id"]
    for key, val in meta.items():
        summary[key] = val
    _write_parquet(summary, silver_table_path(cfg, "payroll_summary"))


def run_timecard_summary_pandas(cfg: SilverRunConfig) -> None:
    crosswalk = pd.read_parquet(_local_path(silver_table_path(cfg, "employee_crosswalk")) / "data.parquet")
    punches = _read_parquet(cfg, "KRONOS", "time_punch")
    pay_periods = pd.read_parquet(_local_path(silver_dimensions_path(cfg, "pay_period")) / "data.parquet")

    punches = punches.merge(crosswalk[["employment_id", "kronos_employee_id"]], on="kronos_employee_id")
    punches["punch_ts"] = pd.to_datetime(punches["punch_timestamp"])
    if "punch_date" in punches.columns:
        punches["punch_date"] = pd.to_datetime(punches["punch_date"]).dt.date
    else:
        punches["punch_date"] = punches["punch_ts"].dt.date
    # ponytail: same IN->OUT within-day pairing ceiling as the Spark path; overnight
    # shifts and unmatched punches are excluded from hours (exceptions still flagged).
    punches = punches.sort_values(["employment_id", "punch_date", "punch_ts"])
    punches["next_type"] = punches.groupby(["employment_id", "punch_date"])["punch_type"].shift(-1)
    punches["next_ts"] = punches.groupby(["employment_id", "punch_date"])["punch_ts"].shift(-1)
    paired = punches[(punches["punch_type"] == "IN") & (punches["next_type"] == "OUT")].copy()
    paired["daily_hours"] = (paired["next_ts"] - paired["punch_ts"]).dt.total_seconds() / 3600.0

    exceptions = (
        punches.groupby(["employment_id", "punch_date"])["exception_code"]
        .apply(lambda s: int((s.fillna("") != "").any()))
        .reset_index(name="has_exception")
    )
    daily = paired.groupby(["employment_id", "punch_date"], as_index=False).agg(daily_hours=("daily_hours", "sum"))
    daily = daily.merge(exceptions, on=["employment_id", "punch_date"], how="left").fillna({"has_exception": 0})

    pay_periods["period_start"] = pd.to_datetime(pay_periods["start_date"]).dt.date
    pay_periods["period_end"] = pd.to_datetime(pay_periods["end_date"]).dt.date

    period_daily = daily.merge(pay_periods[["pay_period_id", "period_start", "period_end"]], how="cross")
    period_daily = period_daily[
        (period_daily["punch_date"] >= period_daily["period_start"])
        & (period_daily["punch_date"] <= period_daily["period_end"])
    ]

    summary = period_daily.groupby(["employment_id", "pay_period_id"], as_index=False).agg(
        total_hours=("daily_hours", lambda s: round(s.sum(), 2)),
        overtime_hours=("daily_hours", lambda s: round(s.apply(lambda h: max(h - DAILY_REGULAR_HOURS, 0)).sum(), 2)),
        exception_flag=("has_exception", "max"),
    )
    summary["timecard_id"] = "TC-" + summary["employment_id"] + "-" + summary["pay_period_id"]
    meta = _metadata(cfg)
    for key, val in meta.items():
        summary[key] = val
    _write_parquet(summary, silver_table_path(cfg, "timecard_summary"))


PANDAS_HANDLERS = {
    "entity_resolution": run_entity_resolution_pandas,
    "dimensions": run_conform_dimensions_pandas,
    "payroll_summary": run_payroll_summary_pandas,
    "timecard_summary": run_timecard_summary_pandas,
}
