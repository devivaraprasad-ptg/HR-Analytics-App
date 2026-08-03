"""Metrics HTTP routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from phase5.api.metrics import service as metrics_service

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


def _resolve_or_400(
    range_key: str,
    start: str | None = None,
    end: str | None = None,
) -> tuple[str, str | None, str | None]:
    try:
        metrics_service.resolve_range(range_key, start, end)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return range_key, start, end


@router.get("/periods")
def periods():
    try:
        return metrics_service.get_available_periods()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/overview")
def overview(
    span_threshold: int = Query(metrics_service.SPAN_THRESHOLD_DEFAULT, ge=1, le=50),
):
    try:
        return metrics_service.get_overview(span_threshold)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/period-drivers")
def period_drivers(
    year: int = Query(..., ge=1900, le=9999),
    month: int = Query(..., ge=1, le=12),
    paygroup: str | None = Query(None),
):
    try:
        return metrics_service.get_period_drivers(year, month, paygroup)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/workforce")
def workforce(
    range: str = Query("6m", alias="range"),  # noqa: A002
    start: str | None = Query(None),
    end: str | None = Query(None),
):
    range_key, start, end = _resolve_or_400(range, start, end)
    try:
        return metrics_service.get_workforce(range_key, start, end)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/organization")
def organization(
    range: str = Query("6m", alias="range"),  # noqa: A002
    start: str | None = Query(None),
    end: str | None = Query(None),
    span_threshold: int = Query(metrics_service.SPAN_THRESHOLD_DEFAULT, ge=1, le=50),
):
    range_key, start, end = _resolve_or_400(range, start, end)
    try:
        return metrics_service.get_organization(range_key, start, end, span_threshold)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/compensation")
def compensation(
    range: str = Query("6m", alias="range"),  # noqa: A002
    start: str | None = Query(None),
    end: str | None = Query(None),
    job_family_id: str | None = Query(None),
    department_id: str | None = Query(None),
    min_employees: int | None = Query(None, ge=2, le=20),
):
    range_key, start, end = _resolve_or_400(range, start, end)
    try:
        return metrics_service.get_compensation(
            range_key,
            start,
            end,
            job_family_id=job_family_id,
            department_id=department_id,
            min_employees=min_employees,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/payroll")
def payroll(
    range: str = Query("6m", alias="range"),  # noqa: A002
    start: str | None = Query(None),
    end: str | None = Query(None),
):
    range_key, start, end = _resolve_or_400(range, start, end)
    try:
        return metrics_service.get_payroll(range_key, start, end)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/time")
def time_metrics(
    range: str = Query("6m", alias="range"),  # noqa: A002
    start: str | None = Query(None),
    end: str | None = Query(None),
):
    range_key, start, end = _resolve_or_400(range, start, end)
    try:
        return metrics_service.get_time(range_key, start, end)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/talent")
def talent(
    range: str = Query("6m", alias="range"),  # noqa: A002
    start: str | None = Query(None),
    end: str | None = Query(None),
):
    range_key, start, end = _resolve_or_400(range, start, end)
    try:
        return metrics_service.get_talent(range_key, start, end)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/insights")
def insights(
    range: str = Query("6m", alias="range"),  # noqa: A002
    start: str | None = Query(None),
    end: str | None = Query(None),
):
    range_key, start, end = _resolve_or_400(range, start, end)
    try:
        return metrics_service.get_insights(range_key, start, end)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/{kpi_id}")
def kpi(
    kpi_id: str,
    span_threshold: int = Query(metrics_service.SPAN_THRESHOLD_DEFAULT, ge=1, le=50),
):
    try:
        return metrics_service.get_kpi(kpi_id, span_threshold)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown KPI: {kpi_id}") from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc
