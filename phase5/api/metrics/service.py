"""Execute dashboard Cypher against Neo4j."""

from __future__ import annotations

import logging
import os
from calendar import monthrange
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from phase5.api.metrics.queries import QUERIES

logger = logging.getLogger(__name__)

CATALOG_PATH = Path(__file__).resolve().parents[2] / "docs" / "metric_catalog.yaml"

RANGE_TO_MONTHS: dict[str, int] = {
    "3m": 3,
    "6m": 6,
    "12m": 12,
    "all": 0,
}

SPAN_THRESHOLD_DEFAULT = 5
SPAN_THRESHOLD_MIN = 3
SPAN_THRESHOLD_MAX = 15
SPAN_QUERY_KEYS = frozenset({"managers_over_span", "managers_over_span_list"})

# Optional Cypher params so dashboard templates can run without filters.
QUERY_PARAM_DEFAULTS: dict[str, dict[str, Any]] = {
    "salary_by_grade": {"job_family_id": None},
    "compensation_variance": {"department_id": None, "min_employees": 3},
}

MIN_EMPLOYEES_DEFAULT = 3
MIN_EMPLOYEES_MIN = 2
MIN_EMPLOYEES_MAX = 20


def clamp_span_threshold(value: int | None = None) -> int:
    """Clamp span-of-control threshold to the executive UI range (3–15)."""
    if value is None:
        return SPAN_THRESHOLD_DEFAULT
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return SPAN_THRESHOLD_DEFAULT
    return max(SPAN_THRESHOLD_MIN, min(SPAN_THRESHOLD_MAX, parsed))


def clamp_min_employees(value: int | None = None) -> int:
    """Clamp compression sample-size floor (privacy / noise)."""
    if value is None:
        return MIN_EMPLOYEES_DEFAULT
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return MIN_EMPLOYEES_DEFAULT
    return max(MIN_EMPLOYEES_MIN, min(MIN_EMPLOYEES_MAX, parsed))


def _prior_year_month(year: int, month: int) -> tuple[int, int]:
    if month <= 1:
        return year - 1, 12
    return year, month - 1


def _driver_metric(
    metric_id: str,
    label: str,
    current: float | int | None,
    prior: float | int | None,
) -> dict[str, Any]:
    cur = 0 if current is None else current
    prv = 0 if prior is None else prior
    return {
        "id": metric_id,
        "label": label,
        "current": cur,
        "prior": prv,
        "delta": (cur if isinstance(cur, (int, float)) else 0)
        - (prv if isinstance(prv, (int, float)) else 0),
    }


def _parse_ym(ym: str) -> date:
    year_s, month_s = ym.split("-", 1)
    return date(int(year_s), int(month_s), 1)


def _end_of_month(ym: str) -> date:
    year_s, month_s = ym.split("-", 1)
    year, month = int(year_s), int(month_s)
    return date(year, month, monthrange(year, month)[1])


def _shift_months(d: date, delta: int) -> date:
    idx = d.year * 12 + (d.month - 1) + delta
    year, month0 = divmod(idx, 12)
    return date(year, month0 + 1, 1)


def _ym(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def resolve_range(
    range_key: str = "6m",
    start: str | None = None,
    end: str | None = None,
) -> tuple[str, int, dict[str, Any]]:
    """Resolve preset or custom month window into Cypher date bounds."""
    if start and end:
        try:
            start_d = _parse_ym(start)
            end_d = _end_of_month(end)
        except (TypeError, ValueError) as exc:
            raise KeyError(f"Invalid start/end period: {start!r}, {end!r}") from exc
        if start_d > end_d:
            raise KeyError("start must be on or before end")
        span = (end_d.year - start_d.year) * 12 + (end_d.month - start_d.month) + 1
        return (
            "custom",
            span,
            {
                "start_date": start_d.isoformat(),
                "end_date": end_d.isoformat(),
                "start_period": start,
                "end_period": end,
            },
        )

    if range_key not in RANGE_TO_MONTHS:
        raise KeyError(f"Unsupported range: {range_key}")

    months = RANGE_TO_MONTHS[range_key]
    today = date.today()
    if months == 0:
        start_d = date(1900, 1, 1)
        end_d = date(9999, 12, 31)
    else:
        start_d = _shift_months(date(today.year, today.month, 1), -(months - 1))
        end_d = today

    return (
        range_key,
        months,
        {
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
            "start_period": _ym(start_d),
            "end_period": _ym(end_d if months else today),
        },
    )


def prior_window_params(params: dict[str, Any], span_months: int) -> dict[str, Any] | None:
    """Equal-length window immediately before the selected range."""
    if span_months <= 0:
        return None
    try:
        start_d = date.fromisoformat(str(params["start_date"]))
    except (KeyError, TypeError, ValueError):
        return None
    prior_end = start_d.fromordinal(start_d.toordinal() - 1)
    prior_start = _shift_months(date(start_d.year, start_d.month, 1), -span_months)
    return {
        "start_date": prior_start.isoformat(),
        "end_date": prior_end.isoformat(),
        "start_period": _ym(prior_start),
        "end_period": _ym(prior_end),
    }


def get_available_periods() -> dict[str, Any]:
    rows = run_cypher("available_periods")
    periods = [
        f"{int(row['year']):04d}-{int(row['month']):02d}"
        for row in rows
        if row.get("year") is not None and row.get("month") is not None
    ]
    # Deduplicate while preserving order
    seen: set[str] = set()
    ordered: list[str] = []
    for p in periods:
        if p not in seen:
            seen.add(p)
            ordered.append(p)
    return {
        "periods": ordered,
        "min": ordered[0] if ordered else None,
        "max": ordered[-1] if ordered else None,
        "count": len(ordered),
    }


def get_driver():
    from neo4j import GraphDatabase

    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("NEO4J_USER", "neo4j")
    password = os.environ.get("NEO4J_PASSWORD", "")
    if not password:
        raise RuntimeError("NEO4J_PASSWORD is required")
    return GraphDatabase.driver(uri, auth=(user, password))


def run_cypher(cypher_key: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    if cypher_key not in QUERIES:
        raise KeyError(f"Unknown cypher_key: {cypher_key}")
    defaults = QUERY_PARAM_DEFAULTS.get(cypher_key, {})
    merged = {**defaults, **(params or {})}
    driver = get_driver()
    try:
        with driver.session() as session:
            result = session.run(QUERIES[cypher_key], merged)
            return [record.data() for record in result]
    finally:
        driver.close()


def run_cypher_many(
    jobs: list[tuple[str, dict[str, Any] | None]],
) -> list[list[dict[str, Any]]]:
    """Run several Cypher templates concurrently (one Bolt session each)."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    if not jobs:
        return []
    results: list[list[dict[str, Any]] | None] = [None] * len(jobs)

    def _one(index: int, key: str, params: dict[str, Any] | None) -> tuple[int, list[dict[str, Any]]]:
        return index, run_cypher(key, params)

    workers = min(8, max(1, len(jobs)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_one, i, key, params) for i, (key, params) in enumerate(jobs)]
        for fut in as_completed(futures):
            index, rows = fut.result()
            results[index] = rows
    return [rows or [] for rows in results]


def neo4j_reachable() -> bool:
    try:
        driver = get_driver()
        with driver.session() as session:
            session.run("RETURN 1 AS ok").single()
        driver.close()
        return True
    except Exception as exc:  # noqa: BLE001 — health check
        logger.warning("Neo4j health check failed: %s", exc)
        return False


@lru_cache(maxsize=1)
def load_catalog() -> dict[str, Any]:
    with open(CATALOG_PATH, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def scalar_value(rows: list[dict[str, Any]], field: str = "value") -> Any:
    if not rows:
        return None
    return rows[0].get(field)


def tier2_available() -> bool:
    try:
        rows = run_cypher("tier2_available")
        return int(scalar_value(rows) or 0) > 0
    except Exception:  # noqa: BLE001
        return False


def _month_key(year: int, month: int) -> str:
    return f"{int(year):04d}-{int(month):02d}"


def _merge_month_series(
    *series_list: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for rows in series_list:
        for row in rows:
            key = _month_key(row["year"], row["month"])
            bucket = merged.setdefault(
                key,
                {"period": key, "year": int(row["year"]), "month": int(row["month"])},
            )
            for field, value in row.items():
                if field in {"year", "month"}:
                    continue
                bucket[field] = value
    return [merged[k] for k in sorted(merged)]


def _workforce_moves(params: dict[str, Any]) -> list[dict[str, Any]]:
    workforce = _merge_month_series(
        run_cypher("insight_hires_by_month", params),
        run_cypher("insight_terminations_by_month", params),
    )
    for row in workforce:
        row.setdefault("hires", 0)
        row.setdefault("terminations", 0)
    return workforce


def get_overview(span_threshold: int | None = None) -> dict[str, Any]:
    threshold = clamp_span_threshold(span_threshold)
    span_params = {"span_threshold": threshold}
    vacancies = run_cypher("vacancies_summary")
    vac = vacancies[0] if vacancies else {}
    ot = run_cypher("overtime_top_departments")
    salary = run_cypher("salary_by_grade")
    coverage = run_cypher("pay_period_coverage")
    return {
        "active_headcount": scalar_value(run_cypher("active_headcount")),
        "vacancies_summary": {
            "total_vacant": vac.get("total_vacant"),
            "top_department": vac.get("top_department"),
            "top_department_vacancies": vac.get("top_department_vacancies"),
        },
        "managers_over_span": scalar_value(run_cypher("managers_over_span", span_params)),
        "managers_zero_reports": scalar_value(run_cypher("managers_zero_reports")),
        "span_threshold": threshold,
        "salary_by_grade": salary,
        "pay_period_coverage": coverage[:5],
        "overtime_top_departments": ot[:3],
        "timecard_exceptions": scalar_value(run_cypher("timecard_exceptions")),
        "payroll_note": load_catalog().get("rules", {}).get("payroll_note", ""),
    }


def get_kpi(kpi_id: str, span_threshold: int | None = None) -> dict[str, Any]:
    if kpi_id not in QUERIES:
        raise KeyError(kpi_id)
    params: dict[str, Any] | None = None
    if kpi_id in SPAN_QUERY_KEYS:
        params = {"span_threshold": clamp_span_threshold(span_threshold)}
    rows = run_cypher(kpi_id, params)
    if len(rows) == 1 and set(rows[0].keys()) <= {"value"}:
        return {"id": kpi_id, "value": rows[0].get("value"), "rows": rows}
    return {"id": kpi_id, "rows": rows}


def get_payroll(range_key: str = "6m", start: str | None = None, end: str | None = None) -> dict[str, Any]:
    range_key, months, params = resolve_range(range_key, start, end)
    payroll_monthly = run_cypher("insight_payroll_by_month", params)
    payroll_by_pg = _group_month_series(run_cypher("insight_payroll_by_paygroup_month", params), "paygroup_id")
    return {
        "range": range_key,
        "months": months,
        "filters": {
            "paygroups": [row["paygroup_id"] for row in run_cypher("list_paygroups")],
        },
        "pay_period_coverage": run_cypher("range_pay_period_coverage", params),
        "payroll_by_paygroup": run_cypher("range_payroll_by_paygroup", params),
        "top_pay_element": run_cypher("range_top_pay_element", params),
        "negative_net_pay": scalar_value(run_cypher("range_negative_net_pay", params)),
        "payroll_monthly": payroll_monthly,
        "payroll_monthly_by_paygroup": payroll_by_pg,
        "payroll_note": load_catalog().get("rules", {}).get("payroll_note", ""),
    }


def get_time(range_key: str = "6m", start: str | None = None, end: str | None = None) -> dict[str, Any]:
    range_key, months, params = resolve_range(range_key, start, end)
    time_monthly = run_cypher("insight_time_by_month", params)
    time_by_pg = _group_month_series(run_cypher("insight_time_by_paygroup_month", params), "paygroup_id")
    return {
        "range": range_key,
        "months": months,
        "filters": {
            "paygroups": [row["paygroup_id"] for row in run_cypher("list_paygroups")],
        },
        "overtime_top_departments": run_cypher("range_overtime_top_departments", params),
        "timecard_exceptions": scalar_value(run_cypher("range_timecard_exceptions", params)),
        "avg_hours_per_period": scalar_value(run_cypher("range_avg_hours", params)),
        "fmla_approved": scalar_value(run_cypher("range_fmla_approved", params)),
        "time_monthly": time_monthly,
        "time_monthly_by_paygroup": time_by_pg,
    }


def get_workforce(range_key: str = "6m", start: str | None = None, end: str | None = None) -> dict[str, Any]:
    range_key, months, params = resolve_range(range_key, start, end)
    hires_jf = run_cypher("insight_hires_by_job_family_month", params)
    terms_jf = run_cypher("insight_terms_by_job_family_month", params)
    by_family = _merge_grouped_series(
        _group_month_series(hires_jf, "job_family_id"),
        _group_month_series(terms_jf, "job_family_id"),
    )
    families = [
        {"id": row["job_family_id"], "name": row["job_family_name"]}
        for row in run_cypher("list_job_families")
        if row["job_family_id"] in by_family
    ]
    return {
        "range": range_key,
        "months": months,
        "filters": {"job_families": families},
        "headcount_by_job_family": run_cypher("headcount_by_job_family"),
        "hires_by_job_family": run_cypher("range_hires_by_job_family", params),
        "workforce_moves": _workforce_moves(params),
        "workforce_moves_by_job_family": by_family,
        "vacancies_top10": run_cypher("vacancies_top10"),
        "position_status_mix": run_cypher("position_status_mix"),
    }


def get_organization(
    range_key: str = "6m",
    start: str | None = None,
    end: str | None = None,
    span_threshold: int | None = None,
) -> dict[str, Any]:
    range_key, months, params = resolve_range(range_key, start, end)
    threshold = clamp_span_threshold(span_threshold)
    span_params = {"span_threshold": threshold}
    return {
        "range": range_key,
        "months": months,
        "span_threshold": threshold,
        "divisions_by_legal_entity": run_cypher("divisions_by_legal_entity"),
        "managers_over_span_list": run_cypher("managers_over_span_list", span_params),
        "managers_zero_reports_list": run_cypher("managers_zero_reports_list"),
        "workforce_moves": _workforce_moves(params),
        "managers_over_span": scalar_value(run_cypher("managers_over_span", span_params)),
        "managers_zero_reports": scalar_value(run_cypher("managers_zero_reports")),
    }


def get_period_drivers(
    year: int,
    month: int,
    paygroup_id: str | None = None,
) -> dict[str, Any]:
    if year < 1900 or year > 9999 or month < 1 or month > 12:
        raise KeyError(f"Invalid period: {year}-{month}")

    pg = paygroup_id if paygroup_id and paygroup_id != "all" else None
    prior_y, prior_m = _prior_year_month(year, month)
    current_params = {"year": year, "month": month, "paygroup_id": pg}
    prior_params = {"year": prior_y, "month": prior_m, "paygroup_id": pg}

    current_payroll = run_cypher("period_payroll_totals", current_params)
    prior_payroll = run_cypher("period_payroll_totals", prior_params)
    current_time = run_cypher("period_time_totals", current_params)
    prior_time = run_cypher("period_time_totals", prior_params)
    by_pg_rows = run_cypher("period_payroll_by_paygroup", {"year": year, "month": month})
    elements = run_cypher("period_top_pay_elements", current_params)
    active = scalar_value(run_cypher("active_headcount"))

    cur_p = current_payroll[0] if current_payroll else {}
    prv_p = prior_payroll[0] if prior_payroll else {}
    cur_t = current_time[0] if current_time else {}
    prv_t = prior_time[0] if prior_time else {}

    people_paid = cur_p.get("employees_paid") or 0
    gross_total = float(cur_p.get("total_gross_pay") or 0)
    by_paygroup: list[dict[str, Any]] = []
    for row in by_pg_rows:
        amount = float(row.get("total_gross_pay") or 0)
        by_paygroup.append(
            {
                "paygroup_id": row.get("paygroup_id"),
                "total_gross_pay": amount,
                "employees_paid": row.get("employees_paid") or 0,
                "share_pct": round((100.0 * amount / gross_total), 1) if gross_total else 0.0,
            }
        )

    return {
        "period": _month_key(year, month),
        "prior_period": _month_key(prior_y, prior_m),
        "paygroup_id": pg,
        "drivers": [
            _driver_metric(
                "gross_pay",
                "Gross pay",
                cur_p.get("total_gross_pay"),
                prv_p.get("total_gross_pay"),
            ),
            _driver_metric(
                "people_paid",
                "People paid",
                cur_p.get("employees_paid"),
                prv_p.get("employees_paid"),
            ),
            _driver_metric(
                "overtime_hours",
                "Overtime hours",
                cur_t.get("overtime_hours"),
                prv_t.get("overtime_hours"),
            ),
            _driver_metric(
                "exceptions",
                "Timecard exceptions",
                cur_t.get("exception_count"),
                prv_t.get("exception_count"),
            ),
        ],
        "by_paygroup": by_paygroup,
        "top_pay_elements": [
            {
                "code": row.get("pay_element_code"),
                "description": row.get("description"),
                "category": row.get("category"),
                "total_amount": row.get("total_amount"),
            }
            for row in elements
        ],
        "coverage": {
            "active_headcount": active,
            "people_paid": people_paid,
            "gap": (active or 0) - (people_paid or 0),
        },
    }


def get_compensation(
    range_key: str = "6m",
    start: str | None = None,
    end: str | None = None,
    job_family_id: str | None = None,
    department_id: str | None = None,
    min_employees: int | None = None,
) -> dict[str, Any]:
    range_key, months, params = resolve_range(range_key, start, end)
    family = (job_family_id or "").strip() or None
    department = (department_id or "").strip() or None
    min_n = clamp_min_employees(min_employees)

    salary_params = {"job_family_id": family}
    variance_params = {"department_id": department, "min_employees": min_n}

    families, departments, salary, variance = run_cypher_many(
        [
            ("list_job_families", None),
            ("list_departments", None),
            ("salary_by_grade", salary_params),
            ("compensation_variance", variance_params),
        ]
    )

    return {
        "range": range_key,
        "months": months,
        "applied_filters": {
            "job_family_id": family,
            "department_id": department,
            "min_employees": min_n,
        },
        "filters": {
            "job_families": [
                {"id": row["job_family_id"], "name": row.get("job_family_name") or row["job_family_id"]}
                for row in families
                if row.get("job_family_id")
            ],
            "departments": [
                {
                    "id": row["department_id"],
                    "name": row.get("department_name") or row["department_id"],
                }
                for row in departments
                if row.get("department_id")
            ],
        },
        "salary_by_grade": salary,
        "compensation_variance": variance,
        "salary_changes": scalar_value(run_cypher("range_salary_changes", params)),
        "snapshot_note": (
            "Pay by grade and compression are current snapshots; "
            "the selected period applies to the pay-change count."
        ),
    }


def get_talent(range_key: str = "6m", start: str | None = None, end: str | None = None) -> dict[str, Any]:
    range_key, months, params = resolve_range(range_key, start, end)
    available = tier2_available()
    if not available:
        return {
            "available": False,
            "reason": "Tier 2 PerformanceReview nodes not loaded",
            "range": range_key,
            "months": months,
            "terminated_rehired": run_cypher("range_terminated_rehired", params),
            "workforce_moves": _workforce_moves(params),
        }
    return {
        "available": True,
        "range": range_key,
        "months": months,
        "rating_by_job_family": run_cypher("rating_by_job_family"),
        "top_skills_high_performers": run_cypher("top_skills_high_performers"),
        "medical_enrollment_pct": run_cypher("medical_enrollment_pct"),
        "terminated_rehired": run_cypher("range_terminated_rehired", params),
        "workforce_moves": _workforce_moves(params),
    }


def _group_month_series(
    rows: list[dict[str, Any]],
    group_key: str,
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        gid = str(row.get(group_key) or "")
        if not gid:
            continue
        period = _month_key(row["year"], row["month"])
        item = {"period": period, "year": int(row["year"]), "month": int(row["month"])}
        for field, value in row.items():
            if field in {"year", "month", group_key}:
                continue
            if field.endswith("_name"):
                continue
            item[field] = value
        grouped.setdefault(gid, []).append(item)
    for gid in grouped:
        grouped[gid] = sorted(grouped[gid], key=lambda r: r["period"])
    return grouped


def _merge_grouped_series(
    left: dict[str, list[dict[str, Any]]],
    right: dict[str, list[dict[str, Any]]],
) -> dict[str, list[dict[str, Any]]]:
    keys = set(left) | set(right)
    merged: dict[str, list[dict[str, Any]]] = {}
    for key in keys:
        merged[key] = _merge_month_series(left.get(key, []), right.get(key, []))
        for row in merged[key]:
            row.setdefault("hires", 0)
            row.setdefault("terminations", 0)
            row.setdefault("employees_paid", 0)
            row.setdefault("overtime_hours", 0)
            row.setdefault("exception_count", 0)
    return merged


def _build_risk_signals(
    ot_depts: list[dict[str, Any]],
    exception_depts: list[dict[str, Any]],
    vacancies: list[dict[str, Any]],
    highlights: dict[str, Any],
) -> dict[str, Any]:
    """Department hotspots + rule-based why/consequence copy for Overview risk cards."""
    vac_by_name = {
        str(row.get("department_name") or "").strip().lower(): int(
            row.get("vacant_position_count") or row.get("vacant_count") or 0
        )
        for row in vacancies
        if row.get("department_name")
    }

    total_ot = 0.0
    for row in ot_depts:
        try:
            total_ot += float(row.get("overtime_hours") or 0)
        except (TypeError, ValueError):
            continue

    capacity_hotspots: list[dict[str, Any]] = []
    for row in ot_depts[:8]:
        name = str(row.get("department_name") or "Department")
        hours = float(row.get("overtime_hours") or 0)
        share = round(100.0 * hours / total_ot, 1) if total_ot else 0.0
        capacity_hotspots.append(
            {
                "department_id": row.get("department_id"),
                "department_name": name,
                "overtime_hours": hours,
                "share_pct": share,
                "vacant_positions": vac_by_name.get(name.lower()),
            }
        )

    total_ex = 0
    for row in exception_depts:
        try:
            total_ex += int(row.get("exception_count") or 0)
        except (TypeError, ValueError):
            continue

    compliance_hotspots: list[dict[str, Any]] = []
    for row in exception_depts[:8]:
        name = str(row.get("department_name") or "Department")
        count = int(row.get("exception_count") or 0)
        share = round(100.0 * count / total_ex, 1) if total_ex else 0.0
        compliance_hotspots.append(
            {
                "department_id": row.get("department_id"),
                "department_name": name,
                "exception_count": count,
                "share_pct": share,
            }
        )

    ot_delta = highlights.get("overtime_hours_delta")
    ex_delta = highlights.get("exception_count_delta")
    top_cap = capacity_hotspots[0] if capacity_hotspots else None
    top_comp = compliance_hotspots[0] if compliance_hotspots else None

    capacity_why: list[str] = []
    capacity_impact: list[str] = []
    if top_cap:
        capacity_why.append(
            f"{top_cap['department_name']} leads OT ({top_cap['share_pct']}% share)."
        )
        if top_cap.get("vacant_positions"):
            capacity_why[0] += f" {top_cap['vacant_positions']} open vacancies in that department."
        elif isinstance(ot_delta, (int, float)) and ot_delta != 0:
            direction = "up" if ot_delta > 0 else "down"
            capacity_why[0] += f" Company OT {direction} {abs(ot_delta):,.0f} hrs vs prior window."
        capacity_impact.append("Concentrated OT raises cost and coverage risk.")
    else:
        capacity_why.append("No department OT hotspot in this window.")
        capacity_impact.append("Monitor OT by department as staffing changes.")

    compliance_why: list[str] = []
    compliance_impact: list[str] = []
    if top_comp:
        compliance_why.append(
            f"{top_comp['department_name']} leads exceptions ({top_comp['share_pct']}% share)."
        )
        if isinstance(ex_delta, (int, float)) and ex_delta != 0:
            direction = "up" if ex_delta > 0 else "down"
            compliance_why[0] += (
                f" Exceptions {direction} {abs(ex_delta):,.0f} vs prior window."
            )
        compliance_impact.append("Elevated exceptions increase payroll rework and audit risk.")
    else:
        compliance_why.append("No department exception hotspot in this window.")
        compliance_impact.append("Keep watching exception trends with OT and headcount.")

    return {
        "capacity": {
            "label": "Capacity",
            "metric": "overtime_hours",
            "hotspots": capacity_hotspots,
            "why": capacity_why,
            "consequences": capacity_impact,
            "cta": {"to": "/time", "label": "Review Time & Attendance"},
        },
        "compliance": {
            "label": "Compliance",
            "metric": "exception_count",
            "hotspots": compliance_hotspots,
            "why": compliance_why,
            "consequences": compliance_impact,
            "cta": {"to": "/time", "label": "Review exceptions"},
        },
    }


def get_insights(range_key: str = "6m", start: str | None = None, end: str | None = None) -> dict[str, Any]:
    range_key, months, params = resolve_range(range_key, start, end)

    (
        payroll,
        time_rows,
        ot_depts,
        exception_depts,
        salary,
        hires,
        terminations,
        payroll_pg_rows,
        time_pg_rows,
        hires_jf,
        terms_jf,
        paygroups_rows,
        job_family_rows,
        vacancies,
    ) = run_cypher_many(
        [
            ("insight_payroll_by_month", params),
            ("insight_time_by_month", params),
            ("insight_overtime_by_department", params),
            ("insight_exceptions_by_department", params),
            ("insight_salary_by_grade", None),
            ("insight_hires_by_month", params),
            ("insight_terminations_by_month", params),
            ("insight_payroll_by_paygroup_month", params),
            ("insight_time_by_paygroup_month", params),
            ("insight_hires_by_job_family_month", params),
            ("insight_terms_by_job_family_month", params),
            ("list_paygroups", None),
            ("list_job_families", None),
            ("vacancies_top10", None),
        ]
    )

    payroll_time = _merge_month_series(payroll, time_rows)
    workforce = _merge_month_series(hires, terminations)
    for row in workforce:
        row.setdefault("hires", 0)
        row.setdefault("terminations", 0)

    series_by_paygroup = _merge_grouped_series(
        _group_month_series(payroll_pg_rows, "paygroup_id"),
        _group_month_series(time_pg_rows, "paygroup_id"),
    )
    workforce_by_family = _merge_grouped_series(
        _group_month_series(hires_jf, "job_family_id"),
        _group_month_series(terms_jf, "job_family_id"),
    )

    latest_payroll = payroll_time[-1] if payroll_time else {}
    point_count = len(payroll_time)

    def _sum_field(rows: list[dict[str, Any]], field: str) -> float:
        total = 0.0
        for row in rows:
            try:
                total += float(row.get(field) or 0)
            except (TypeError, ValueError):
                continue
        return round(total, 2)

    def _avg_field(rows: list[dict[str, Any]], field: str) -> float | None:
        if not rows:
            return None
        return round(_sum_field(rows, field) / len(rows), 2)

    # Prior equal-length window for comparison.
    prior_window: list[dict[str, Any]] = []
    prior = prior_window_params(params, months)
    if prior and point_count > 0:
        prior_payroll_rows, prior_time_rows = run_cypher_many(
            [
                ("insight_payroll_by_month", prior),
                ("insight_time_by_month", prior),
            ]
        )
        prior_window = _merge_month_series(prior_payroll_rows, prior_time_rows)[-point_count:]

    def _window_delta(field: str) -> float | None:
        if not payroll_time or not prior_window:
            return None
        try:
            return round(_sum_field(payroll_time, field) - _sum_field(prior_window, field), 2)
        except (TypeError, ValueError):
            return None

    paygroups = [row["paygroup_id"] for row in paygroups_rows]
    jf_names = {
        str(row["job_family_id"]): str(row.get("job_family_name") or row["job_family_id"])
        for row in job_family_rows
    }
    job_families = [
        {"id": row["job_family_id"], "name": row["job_family_name"]}
        for row in job_family_rows
        if row["job_family_id"] in workforce_by_family
    ]

    highlights = {
        "latest_period": latest_payroll.get("period"),
        "employees_paid": _sum_field(payroll_time, "employees_paid"),
        "employees_paid_avg": _avg_field(payroll_time, "employees_paid"),
        "employees_paid_delta": _window_delta("employees_paid"),
        "overtime_hours": _sum_field(payroll_time, "overtime_hours"),
        "overtime_hours_avg": _avg_field(payroll_time, "overtime_hours"),
        "overtime_hours_delta": _window_delta("overtime_hours"),
        "exception_count": _sum_field(payroll_time, "exception_count"),
        "exception_count_avg": _avg_field(payroll_time, "exception_count"),
        "exception_count_delta": _window_delta("exception_count"),
        "total_gross_pay": _sum_field(payroll_time, "total_gross_pay"),
        "total_gross_pay_avg": _avg_field(payroll_time, "total_gross_pay"),
        "total_gross_pay_delta": _window_delta("total_gross_pay"),
        "comparison_label": "vs prior equal window" if prior_window else "whole history selected",
    }

    return {
        "range": range_key,
        "months": months,
        "filters": {
            "paygroups": paygroups,
            "job_families": job_families,
        },
        "series": {
            "payroll_and_time": payroll_time,
            "workforce_moves": workforce,
        },
        "series_by_paygroup": series_by_paygroup,
        "series_by_job_family": workforce_by_family,
        "job_family_names": jf_names,
        "breakdowns": {
            "overtime_by_department": ot_depts,
            "exceptions_by_department": exception_depts,
            "salary_by_grade": salary,
        },
        "risk_signals": _build_risk_signals(ot_depts, exception_depts, vacancies, highlights),
        "window": {
            "start_period": payroll_time[0]["period"] if payroll_time else params.get("start_period"),
            "end_period": payroll_time[-1]["period"] if payroll_time else params.get("end_period"),
            "point_count": point_count,
            "requested_start": params.get("start_period"),
            "requested_end": params.get("end_period"),
        },
        "highlights": highlights,
        "payroll_note": load_catalog().get("rules", {}).get("payroll_note", ""),
    }
