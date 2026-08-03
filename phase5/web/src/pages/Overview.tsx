import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { InsightsResponse, OverviewResponse, PeriodDriversResponse } from "../types/metrics";
import { InsightCharts } from "../components/InsightCharts";
import { KpiTile } from "../components/KpiTile";
import { PageShell } from "../components/PageShell";
import { PeriodDriversPanel } from "../components/PeriodDriversPanel";
import { WhereToActStrip } from "../components/WhereToActStrip";
import { usePeriodRange } from "../hooks/usePeriodRange";
import { formatCompact, formatCurrency } from "../utils/format";

/** Company default for overview span overload — adjust only on Organization. */
const SPAN_RULE = 5;

export function OverviewPage() {
  const { selection, setSelection } = usePeriodRange();
  const [data, setData] = useState<InsightsResponse | null>(null);
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedPeriod, setSelectedPeriod] = useState<string | null>(null);
  const [driversPaygroup, setDriversPaygroup] = useState("all");
  const [drivers, setDrivers] = useState<PeriodDriversResponse | null>(null);
  const [driversLoading, setDriversLoading] = useState(false);
  const [driversError, setDriversError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    setData(null);

    Promise.all([
      api.insights(selection, controller.signal),
      api.overview(SPAN_RULE, controller.signal).catch(() => null),
    ])
      .then(([insights, ov]) => {
        setData(insights);
        setOverview(ov);
      })
      .catch((err: Error) => {
        if (err.name === "AbortError") return;
        setError(err.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [selection]);

  useEffect(() => {
    if (!selectedPeriod) {
      setDrivers(null);
      setDriversError(null);
      return;
    }
    const [yearS, monthS] = selectedPeriod.split("-");
    const year = Number(yearS);
    const month = Number(monthS);
    if (!year || !month) return;

    const controller = new AbortController();
    setDriversLoading(true);
    setDriversError(null);
    api
      .periodDrivers(year, month, driversPaygroup, controller.signal)
      .then(setDrivers)
      .catch((err: Error) => {
        if (err.name === "AbortError") return;
        setDrivers(null);
        setDriversError(err.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setDriversLoading(false);
      });

    return () => controller.abort();
  }, [selectedPeriod, driversPaygroup]);

  const selectionKey =
    selection.mode === "custom"
      ? `${selection.start}:${selection.end}`
      : selection.range;

  const avgSalary = useMemo(() => {
    const grades = overview?.salary_by_grade ?? data?.breakdowns.salary_by_grade ?? [];
    if (!grades.length) return null;
    const total = grades.reduce((s, g) => s + Number(g.avg_base_salary ?? 0), 0);
    return total / grades.length;
  }, [overview, data]);

  const topOt = overview?.overtime_top_departments?.[0] ?? data?.breakdowns.overtime_by_department?.[0];
  const h = data?.highlights;
  const paidSeries = data?.series.payroll_and_time ?? [];
  const latestPaid = paidSeries[paidSeries.length - 1]?.employees_paid;
  const active = overview?.active_headcount ?? null;
  const lagGap =
    active != null && latestPaid != null ? Number(active) - Number(latestPaid) : null;

  const otHours =
    topOt && "total_overtime_hours" in topOt
      ? Number(topOt.total_overtime_hours)
      : Number((topOt as { overtime_hours?: number } | undefined)?.overtime_hours ?? 0);
  const otName =
    topOt && "department_name" in topOt
      ? String(topOt.department_name)
      : String((topOt as { department_name?: string } | undefined)?.department_name ?? "");

  return (
    <PageShell
      title="Overview"
      selection={selection}
      onSelectionChange={setSelection}
      loading={loading}
      error={error}
    >
      <div className="grid-kpis grid-kpis-8">
        <KpiTile
          label="Active workforce"
          value={loading ? null : formatCompact(overview?.active_headcount ?? h?.employees_paid)}
          loading={loading}
        />
        <KpiTile
          label="Open positions"
          value={loading ? null : formatCompact(overview?.vacancies_summary?.total_vacant)}
          loading={loading}
        />
        <KpiTile
          label="Gross pay"
          value={loading ? null : formatCurrency(h?.total_gross_pay)}
          loading={loading}
          delta={
            h?.total_gross_pay_delta != null && h.total_gross_pay_delta !== 0
              ? `${h.total_gross_pay_delta > 0 ? "▲" : "▼"} ${formatCurrency(Math.abs(h.total_gross_pay_delta))}`
              : undefined
          }
          deltaTone={
            (h?.total_gross_pay_delta ?? 0) > 0 ? "up" : (h?.total_gross_pay_delta ?? 0) < 0 ? "down" : "flat"
          }
          sparkline={(data?.series.payroll_and_time ?? []).map((r) => Number(r.total_gross_pay ?? 0))}
          sparkColor="#3b82f6"
        />
        <KpiTile
          label="Avg compensation"
          value={loading ? null : formatCurrency(avgSalary)}
          loading={loading}
        />
        <KpiTile
          label="Overtime hours"
          value={loading ? null : formatCompact(h?.overtime_hours)}
          loading={loading}
          delta={
            h?.overtime_hours_delta != null && h.overtime_hours_delta !== 0
              ? `${h.overtime_hours_delta > 0 ? "▲" : "▼"} ${formatCompact(Math.abs(h.overtime_hours_delta))}`
              : undefined
          }
          deltaTone={(h?.overtime_hours_delta ?? 0) > 0 ? "up" : (h?.overtime_hours_delta ?? 0) < 0 ? "down" : "flat"}
          sparkline={(data?.series.payroll_and_time ?? []).map((r) => Number(r.overtime_hours ?? 0))}
          sparkColor="#f59e0b"
        />
        <KpiTile
          label="Timecard exceptions"
          value={loading ? null : formatCompact(overview?.timecard_exceptions ?? h?.exception_count)}
          loading={loading}
        />
        <KpiTile
          label="Span overload"
          value={loading ? null : formatCompact(overview?.managers_over_span)}
          loading={loading}
        />
        <KpiTile
          label="Empty manager seats"
          value={loading ? null : formatCompact(overview?.managers_zero_reports)}
          loading={loading}
        />
      </div>

      <WhereToActStrip
        loading={loading}
        fillTotal={overview?.vacancies_summary?.total_vacant}
        fillDepartment={overview?.vacancies_summary?.top_department}
        fillDeptVacancies={overview?.vacancies_summary?.top_department_vacancies}
        loadDepartment={otName || null}
        loadHours={otHours || null}
        loadWhy={data?.risk_signals?.capacity?.why?.[0] ?? null}
        spanCount={overview?.managers_over_span}
        spanRule={SPAN_RULE}
        lagGap={lagGap}
        activeHeadcount={active}
        latestPaid={latestPaid}
      />

      <PeriodDriversPanel data={drivers} loading={driversLoading} error={driversError} />

      <InsightCharts
        key={selectionKey}
        data={data}
        loading={loading}
        selectedPeriod={selectedPeriod}
        onPeriodSelect={setSelectedPeriod}
        driversPaygroup={driversPaygroup}
        onDriversPaygroupChange={setDriversPaygroup}
      />
    </PageShell>
  );
}
