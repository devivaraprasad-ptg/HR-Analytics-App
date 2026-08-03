import { useMemo, useState } from "react";
import type { InsightsResponse } from "../types/metrics";
import {
  formatCompact,
  formatCurrency,
  formatHours,
  formatPeriodLabel,
  truncateLabel,
} from "../utils/format";
import { AreaSeriesChart, CategoryBarChart, DualBarSeriesChart } from "./SimpleCharts";
import { RiskSignalsPanel } from "./RiskSignalsPanel";
import { SectionBand } from "./SectionBand";

type SeriesPoint = {
  period: string;
  year?: number;
  month?: number;
  employees_paid?: number;
  total_gross_pay?: number;
  total_net_pay?: number;
  overtime_hours?: number;
  exception_count?: number;
  avg_hours?: number;
  hires?: number;
  terminations?: number;
};

type Props = {
  data: InsightsResponse | null;
  loading: boolean;
  selectedPeriod?: string | null;
  onPeriodSelect?: (period: string) => void;
  driversPaygroup?: string;
  onDriversPaygroupChange?: (value: string) => void;
};

function takeawayFromSeries(
  series: SeriesPoint[],
  kind: "payroll" | "overtime" | "risk" | "gross" | "workforce",
) {
  const latest = series[series.length - 1];
  const prior = series[series.length - 2];
  if (!latest) return undefined;
  if (kind === "payroll" && prior) {
    const paidDelta =
      latest.employees_paid != null && prior.employees_paid != null
        ? latest.employees_paid - prior.employees_paid
        : null;
    return `${formatPeriodLabel(latest.period)}: ${formatCompact(latest.employees_paid)} people paid${
      paidDelta === null
        ? ""
        : paidDelta >= 0
          ? ` · up ${formatCompact(paidDelta)}`
          : ` · down ${formatCompact(Math.abs(paidDelta))}`
    }`;
  }
  if (kind === "overtime" && prior) {
    const otDelta =
      latest.overtime_hours != null && prior.overtime_hours != null
        ? latest.overtime_hours - prior.overtime_hours
        : null;
    return `${formatPeriodLabel(latest.period)}: ${formatHours(latest.overtime_hours)}${
      otDelta === null
        ? ""
        : otDelta >= 0
          ? ` · up ${formatCompact(otDelta)}`
          : ` · down ${formatCompact(Math.abs(otDelta))}`
    }`;
  }
  if (kind === "risk") {
    return `${formatCompact(latest.exception_count)} exceptions in ${formatPeriodLabel(latest.period)}`;
  }
  if (kind === "gross") {
    return `${formatCurrency(latest.total_gross_pay)} in ${formatPeriodLabel(latest.period)}`;
  }
  if (kind === "workforce") {
    return `${formatPeriodLabel(latest.period)}: ${formatCompact(latest.hires)} hires · ${formatCompact(latest.terminations)} exits`;
  }
  return undefined;
}

export function InsightCharts({
  data,
  loading,
  selectedPeriod,
  onPeriodSelect,
  driversPaygroup = "all",
  onDriversPaygroupChange,
}: Props) {
  const [paidPaygroup, setPaidPaygroup] = useState("all");
  const [grossPaygroup, setGrossPaygroup] = useState(driversPaygroup);
  const [jobFamily, setJobFamily] = useState("all");
  const setGrossAndDrivers = (value: string) => {
    setGrossPaygroup(value);
    onDriversPaygroupChange?.(value);
  };

  const paygroupOptions = useMemo(
    () => [
      { value: "all", label: "All pay groups" },
      ...((data?.filters.paygroups ?? []).map((id) => ({ value: id, label: id })) ?? []),
    ],
    [data?.filters.paygroups],
  );

  const jobFamilyOptions = useMemo(
    () => [
      { value: "all", label: "All job families" },
      ...((data?.filters.job_families ?? []).map((jf) => ({
        value: jf.id,
        label: truncateLabel(jf.name, 28),
      })) ?? []),
    ],
    [data?.filters.job_families],
  );

  const seriesForPaygroup = (paygroup: string): SeriesPoint[] => {
    if (!data) return [];
    if (paygroup === "all") return data.series.payroll_and_time;
    return data.series_by_paygroup?.[paygroup] ?? [];
  };

  const paidSeries = useMemo(() => seriesForPaygroup(paidPaygroup), [data, paidPaygroup]);
  const riskSeries = useMemo(() => data?.series.payroll_and_time ?? [], [data]);
  const grossSeries = useMemo(() => seriesForPaygroup(grossPaygroup), [data, grossPaygroup]);

  const workforce = useMemo((): SeriesPoint[] => {
    if (!data) return [];
    if (jobFamily === "all") return data.series.workforce_moves;
    return data.series_by_job_family?.[jobFamily] ?? [];
  }, [data, jobFamily]);

  const overtimeDepts = useMemo(() => {
    const rows = data?.breakdowns.overtime_by_department ?? [];
    const total = rows.reduce((sum, row) => sum + Number(row.overtime_hours ?? 0), 0) || 1;
    return rows.map((row) => ({
      ...row,
      short_name: truncateLabel(row.department_name, 20),
      department_share: Math.round((1000 * Number(row.overtime_hours ?? 0)) / total) / 10,
    }));
  }, [data?.breakdowns.overtime_by_department]);

  const salary = data?.breakdowns.salary_by_grade ?? [];

  const totalHires = workforce.reduce((s, r) => s + Number(r.hires ?? 0), 0);
  const totalExits = workforce.reduce((s, r) => s + Number(r.terminations ?? 0), 0);
  const net = totalHires - totalExits;
  const totalOt = riskSeries.reduce((s, r) => s + Number(r.overtime_hours ?? 0), 0);
  const totalExceptions = riskSeries.reduce((s, r) => s + Number(r.exception_count ?? 0), 0);
  const topOtDept = overtimeDepts[0];
  const topGrade = salary.length
    ? salary.reduce((best, row) =>
        Number(row.avg_base_salary ?? 0) > Number(best.avg_base_salary ?? 0) ? row : best,
      )
    : null;

  const pgControl = (value: string, onChange: (v: string) => void) => [
    { kind: "select" as const, label: "Pay group", value, options: paygroupOptions, onChange },
  ];

  return (
    <div className="insight-stack">
      <AreaSeriesChart
        wide
        tone="blue"
        eyebrow="Primary signal"
        title="Gross payroll"
        data={grossSeries}
        dataKey="total_gross_pay"
        name="Gross pay"
        money
        loading={loading}
        takeaway={takeawayFromSeries(grossSeries, "gross")}
        controls={pgControl(grossPaygroup, setGrossAndDrivers)}
        selectedPeriod={selectedPeriod}
        onPeriodSelect={onPeriodSelect}
        height={320}
      />

      <SectionBand
        title="Workforce movement"
        question="Where is headcount growing or shrinking?"
        loading={loading}
        stats={[
          { label: "Hires", value: formatCompact(totalHires) },
          { label: "Exits", value: formatCompact(totalExits) },
          { label: "Net", value: `${net >= 0 ? "+" : ""}${formatCompact(net)}` },
          {
            label: "Latest paid",
            value: formatCompact(paidSeries[paidSeries.length - 1]?.employees_paid),
          },
        ]}
      >
        <AreaSeriesChart
          wide
          tone="emerald"
          eyebrow="Coverage"
          title="People paid"
          data={paidSeries}
          dataKey="employees_paid"
          name="People paid"
          color="#34d399"
          loading={loading}
          takeaway={takeawayFromSeries(paidSeries, "payroll")}
          controls={pgControl(paidPaygroup, setPaidPaygroup)}
          onPeriodSelect={onPeriodSelect}
        />
        <DualBarSeriesChart
          wide
          tone="emerald"
          eyebrow="Flow"
          title="Hires vs exits"
          data={workforce}
          leftKey="hires"
          rightKey="terminations"
          leftName="Hires"
          rightName="Exits"
          loading={loading}
          takeaway={takeawayFromSeries(workforce, "workforce")}
          controls={[
            {
              kind: "select",
              label: "Job family",
              value: jobFamily,
              options: jobFamilyOptions,
              onChange: setJobFamily,
            },
          ]}
        />
      </SectionBand>

      <SectionBand
        title="Risk signals"
        question="Which departments are driving overtime and exceptions?"
        loading={loading}
        stats={[
          { label: "OT hours", value: formatCompact(totalOt) },
          { label: "Exceptions", value: formatCompact(totalExceptions) },
          {
            label: "Top OT share",
            value: topOtDept ? `${topOtDept.department_share}%` : "—",
          },
          {
            label: "Departments",
            value: formatCompact(data?.breakdowns.overtime_by_department?.length ?? 0),
          },
        ]}
      >
        <RiskSignalsPanel
          capacity={data?.risk_signals?.capacity}
          compliance={data?.risk_signals?.compliance}
          capacitySeries={riskSeries}
          complianceSeries={riskSeries}
          loading={loading}
          selectedPeriod={selectedPeriod}
          onPeriodSelect={onPeriodSelect}
        />
      </SectionBand>
      <SectionBand
        title="Compensation"
        question="How does pay compare across grades?"
        loading={loading}
        stats={[
          { label: "Grades", value: formatCompact(salary.length) },
          {
            label: "Top avg",
            value: topGrade ? formatCurrency(Number(topGrade.avg_base_salary ?? 0)) : "—",
          },
          {
            label: "Headcount in grades",
            value: formatCompact(salary.reduce((s, r) => s + Number(r.employee_count ?? 0), 0)),
          },
          {
            label: "Band count",
            value: formatCompact(salary.filter((r) => Number(r.avg_base_salary ?? 0) > 0).length),
          },
        ]}
      >
        <CategoryBarChart
          wide
          tone="violet"
          eyebrow="Benchmarks"
          title="Pay by grade"
          data={salary}
          categoryKey="grade_name"
          valueKey="avg_base_salary"
          name="Avg base salary"
          money
          color="#a78bfa"
          loading={loading}
          valueKeys={[
            { value: "avg_base_salary", label: "Avg base salary", money: true },
            { value: "employee_count", label: "Employee count" },
          ]}
        />
      </SectionBand>
    </div>
  );
}
