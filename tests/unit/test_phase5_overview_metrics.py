"""Unit tests for overview span threshold helpers and period-driver shaping."""

from __future__ import annotations

from unittest.mock import patch

from phase5.api.metrics import service as metrics_service


def test_clamp_span_threshold_defaults_and_bounds():
    assert metrics_service.clamp_span_threshold(None) == 5
    assert metrics_service.clamp_span_threshold(5) == 5
    assert metrics_service.clamp_span_threshold(2) == 3
    assert metrics_service.clamp_span_threshold(99) == 15
    assert metrics_service.clamp_span_threshold("7") == 7  # type: ignore[arg-type]
    assert metrics_service.clamp_span_threshold("x") == 5  # type: ignore[arg-type]


def test_prior_year_month():
    assert metrics_service._prior_year_month(2025, 3) == (2025, 2)
    assert metrics_service._prior_year_month(2025, 1) == (2024, 12)


def test_get_overview_passes_span_threshold():
    calls: list[tuple[str, dict | None]] = []

    def fake_run(key: str, params=None):
        calls.append((key, params))
        if key == "vacancies_summary":
            return [
                {
                    "total_vacant": 10,
                    "top_department": "Eng",
                    "top_department_vacancies": 4,
                }
            ]
        if key in {"active_headcount", "managers_over_span", "managers_zero_reports", "timecard_exceptions"}:
            return [{"value": 1}]
        return []

    with (
        patch.object(metrics_service, "run_cypher", side_effect=fake_run),
        patch.object(metrics_service, "load_catalog", return_value={"rules": {"payroll_note": "note"}}),
    ):
        payload = metrics_service.get_overview(8)

    assert payload["span_threshold"] == 8
    span_calls = [c for c in calls if c[0] == "managers_over_span"]
    assert span_calls
    assert span_calls[0][1] == {"span_threshold": 8}


def test_get_period_drivers_builds_deltas():
    def fake_run(key: str, params=None):
        year = (params or {}).get("year")
        month = (params or {}).get("month")
        if key == "period_payroll_totals":
            if year == 2025 and month == 3:
                return [{"employees_paid": 100, "total_gross_pay": 500000.0, "total_net_pay": 400000.0}]
            return [{"employees_paid": 90, "total_gross_pay": 450000.0, "total_net_pay": 360000.0}]
        if key == "period_time_totals":
            if year == 2025 and month == 3:
                return [{"overtime_hours": 1200.0, "exception_count": 20}]
            return [{"overtime_hours": 1000.0, "exception_count": 15}]
        if key == "period_payroll_by_paygroup":
            return [{"paygroup_id": "WG", "total_gross_pay": 500000.0, "employees_paid": 100}]
        if key == "period_top_pay_elements":
            return [
                {
                    "pay_element_code": "REG",
                    "description": "Regular",
                    "category": "earn",
                    "total_amount": 400000.0,
                }
            ]
        if key == "active_headcount":
            return [{"value": 110}]
        return []

    with patch.object(metrics_service, "run_cypher", side_effect=fake_run):
        payload = metrics_service.get_period_drivers(2025, 3)

    assert payload["period"] == "2025-03"
    assert payload["prior_period"] == "2025-02"
    by_id = {d["id"]: d for d in payload["drivers"]}
    assert by_id["gross_pay"]["delta"] == 50000.0
    assert by_id["people_paid"]["delta"] == 10
    assert by_id["overtime_hours"]["delta"] == 200.0
    assert by_id["exceptions"]["delta"] == 5
    assert payload["coverage"]["gap"] == 10
    assert payload["by_paygroup"][0]["share_pct"] == 100.0
    assert payload["top_pay_elements"][0]["code"] == "REG"


def test_get_period_drivers_rejects_bad_month():
    try:
        metrics_service.get_period_drivers(2025, 13)
        assert False, "expected KeyError"
    except KeyError:
        pass


def test_span_cypher_templates_use_parameter():
    from phase5.api.metrics.queries import QUERIES

    assert "$span_threshold" in QUERIES["managers_over_span"]
    assert "$span_threshold" in QUERIES["managers_over_span_list"]


def test_overview_tsx_omits_insight_chips():
    from pathlib import Path

    overview = (
        Path(__file__).resolve().parents[2]
        / "phase5"
        / "web"
        / "src"
        / "pages"
        / "Overview.tsx"
    ).read_text(encoding="utf-8")
    assert "InsightChips" not in overview
    assert "WhereToActStrip" in overview
    assert "PeriodDriversPanel" in overview
