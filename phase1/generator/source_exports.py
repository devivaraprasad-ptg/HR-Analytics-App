from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from phase1.generator.config_loader import GeneratorConfig

from hr_common.schema_maps import HR_BRONZE_RENAMES

# HR column rename: canonical -> hr_ prefixed bronze
_HR_RENAMES = HR_BRONZE_RENAMES


def _rename_hr(df: pd.DataFrame, table: str) -> pd.DataFrame:
    mapping = _HR_RENAMES.get(table, {})
    out = df.copy()
    return out.rename(columns={k: v for k, v in mapping.items() if k in out.columns})


def export_bronze_views(
    canonical: dict[str, pd.DataFrame],
    facts: dict[str, pd.DataFrame],
    cfg: GeneratorConfig,
) -> tuple[dict[str, dict[str, pd.DataFrame]], pd.DataFrame]:
    """Export HR/Kronos/ADP bronze tables + ID mismatch manifest."""
    rng = np.random.default_rng(cfg.seed + 2)
    employees = canonical["employee"]
    n = len(employees)

    # Source ID crosswalk (internal truth)
    crosswalk = pd.DataFrame({
        "canonical_employment_id": employees["employment_id"],
        "hr_employment_id": employees["employment_id"].apply(lambda x: f"HR-{x}"),
        "kronos_employee_id": [f"KRN-{i:08d}" for i in range(n)],
        "adp_employee_id": [f"ADP-{i:08d}" for i in range(n)],
        "kronos_badge_id": [f"BADGE-{rng.integers(10000, 99999)}" for _ in range(n)],
        "adp_file_number": [f"FN-{rng.integers(100000, 999999)}" for _ in range(n)],
    })

    # Apply HR prefix to employment ids in crosswalk for HR export
    crosswalk["hr_employment_id"] = crosswalk["canonical_employment_id"].apply(lambda x: f"HR-{x}")

    manifest_rows: list[dict[str, Any]] = []
    kronos_map = crosswalk.set_index("canonical_employment_id")["kronos_employee_id"].to_dict()
    adp_map = crosswalk.set_index("canonical_employment_id")["adp_employee_id"].to_dict()

    mismatch_n = int(n * cfg.mismatch_rate)
    kronos_mismatch_idx = set(rng.choice(n, size=mismatch_n, replace=False))
    adp_mismatch_idx = set(rng.choice(n, size=mismatch_n, replace=False))

    # Decoy wrong IDs for mismatched rows
    for i in kronos_mismatch_idx:
        eid = employees.iloc[i]["employment_id"]
        wrong = f"KRN-WRONG-{rng.integers(100000, 999999)}"
        kronos_map[eid] = wrong
        manifest_rows.append({
            "source_system": "KRONOS",
            "canonical_employment_id": eid,
            "source_employee_id": wrong,
            "mismatch_type": "kronos_wrong_id",
        })

    for i in adp_mismatch_idx:
        eid = employees.iloc[i]["employment_id"]
        wrong = f"ADP-WRONG-{rng.integers(100000, 999999)}"
        adp_map[eid] = wrong
        manifest_rows.append({
            "source_system": "ADP",
            "canonical_employment_id": eid,
            "source_employee_id": wrong,
            "mismatch_type": "adp_wrong_id",
        })

    manifest = pd.DataFrame(manifest_rows)

    # HR tables
    hr: dict[str, pd.DataFrame] = {}
    for table, df in canonical.items():
        renamed = _rename_hr(df, table)
        if "employment_id" in df.columns:
            renamed = renamed.copy()
            renamed["hr_employment_id"] = renamed["hr_employment_id"].apply(
                lambda x: f"HR-{x}" if not str(x).startswith("HR-") else x
            ) if "hr_employment_id" in renamed.columns else renamed
        # Prefix all employment_id references
        for col in renamed.columns:
            if col == "hr_employment_id" or col == "hr_manager_employment_id":
                renamed[col] = renamed[col].apply(
                    lambda x: f"HR-{x}" if pd.notna(x) and not str(x).startswith("HR-") else x
                )
        hr[table] = renamed

    # Fix HR IDs consistently
    def hr_id(x):
        if pd.isna(x):
            return x
        s = str(x)
        return s if s.startswith("HR-") else f"HR-{s}"

    for tname, df in hr.items():
        for col in df.columns:
            if "employment_id" in col or col in ("hr_person_id",):
                if "person" in col:
                    df[col] = df[col].apply(lambda x: f"HR-{x}" if pd.notna(x) and not str(x).startswith("HR-") else x)
                elif "employment" in col or col == "hr_manager_employment_id":
                    df[col] = df[col].apply(hr_id)

    # Kronos
    kronos_xref = pd.DataFrame({
        "kronos_employee_id": [kronos_map[e] for e in employees["employment_id"]],
        "kronos_badge_id": crosswalk["kronos_badge_id"],
    })
    kronos_sched = canonical.get("schedule", pd.DataFrame()).copy()
    if not kronos_sched.empty:
        kronos_sched = kronos_sched.rename(columns={
            "schedule_id": "kronos_schedule_id",
            "employment_id": "canonical_employment_id",
        })
        kronos_sched["kronos_employee_id"] = kronos_sched["canonical_employment_id"].map(kronos_map)
        kronos_sched = kronos_sched.drop(columns=["canonical_employment_id"])

    punches = facts["time_punch"].copy()
    punches["kronos_employee_id"] = punches["employment_id"].map(kronos_map)
    punches = punches.drop(columns=["employment_id"])

    kronos = {
        "employee_xref": kronos_xref,
        "schedule": kronos_sched,
        "time_punch": punches,
    }

    # ADP
    adp_xref = pd.DataFrame({
        "adp_employee_id": [adp_map[e] for e in employees["employment_id"]],
        "adp_file_number": crosswalk["adp_file_number"],
    })
    adp_pg = _rename_hr(canonical["pay_group"], "pay_group").rename(columns={"hr_paygroup_id": "adp_paygroup_id"})
    adp_pp = _rename_hr(canonical["pay_period"], "pay_period").rename(columns={
        "hr_pay_period_id": "adp_pay_period_id",
        "hr_paygroup_id": "adp_paygroup_id",
    })
    adp_pe = _rename_hr(canonical["pay_element"], "pay_element").rename(columns={
        "hr_pay_element_code": "adp_pay_element_code"
    })

    txns = facts["payroll_transaction"].copy()
    txns["adp_employee_id"] = txns["employment_id"].map(adp_map)
    txns = txns.rename(columns={
        "pay_period_id": "adp_pay_period_id",
        "pay_element_code": "adp_pay_element_code",
    }).drop(columns=["employment_id"])

    adp = {
        "employee_xref": adp_xref,
        "pay_group": adp_pg,
        "pay_period": adp_pp,
        "pay_element": adp_pe,
        "payroll_transaction": txns,
    }

    bronze = {"HR": hr, "KRONOS": kronos, "ADP": adp}
    return bronze, manifest
