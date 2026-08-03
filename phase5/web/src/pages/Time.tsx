import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { PageShell } from "../components/PageShell";
import { AreaSeriesChart, CategoryBarChart } from "../components/SimpleCharts";
import { SectionBand } from "../components/SectionBand";
import { usePeriodRange } from "../hooks/usePeriodRange";
import { formatCompact, truncateLabel } from "../utils/format";

type MonthRow = {
  period?: string;
  year: number;
  month: number;
  overtime_hours?: number;
  exception_count?: number;
  avg_hours?: number;
};

export function TimePage() {
  const { selection, setSelection } = usePeriodRange();
  const [otPaygroup, setOtPaygroup] = useState("all");
  const [exceptionPaygroup, setExceptionPaygroup] = useState("all");
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    setData(null);
    api
      .time(selection, controller.signal)
      .then((payload) => setData(payload))
      .catch((err: Error) => {
        if (err.name === "AbortError") return;
        setError(err.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [selection]);

  const paygroups = (data?.filters as { paygroups?: string[] } | undefined)?.paygroups ?? [];
  const paygroupOptions = useMemo(
    () => [{ value: "all", label: "All pay groups" }, ...paygroups.map((id) => ({ value: id, label: id }))],
    [paygroups],
  );

  const monthlyFor = (paygroup: string) => {
    const byPg = data?.time_monthly_by_paygroup as Record<string, MonthRow[]> | undefined;
    const rows =
      paygroup === "all"
        ? ((data?.time_monthly as MonthRow[] | undefined) ?? [])
        : (byPg?.[paygroup] ?? []);
    return rows.map((row) => ({
      period: row.period ?? `${row.year}-${String(row.month).padStart(2, "0")}`,
      overtime_hours: Number(row.overtime_hours ?? 0),
      exception_count: Number(row.exception_count ?? 0),
      avg_hours: Number(row.avg_hours ?? 0),
    }));
  };

  const otMonthly = useMemo(() => monthlyFor(otPaygroup), [data, otPaygroup]);
  const exceptionMonthly = useMemo(() => monthlyFor(exceptionPaygroup), [data, exceptionPaygroup]);

  const departments = useMemo(
    () =>
      ((data?.overtime_top_departments as Array<Record<string, string | number>>) ?? []).map((row) => ({
        ...row,
        department_name: truncateLabel(String(row.department_name ?? ""), 20),
        total_overtime_hours: Number(row.total_overtime_hours ?? 0),
      })),
    [data?.overtime_top_departments],
  );

  const totalOt = otMonthly.reduce((s, r) => s + r.overtime_hours, 0);
  const totalEx = exceptionMonthly.reduce((s, r) => s + r.exception_count, 0);

  return (
    <PageShell
      title="Time & Attendance"
      selection={selection}
      onSelectionChange={setSelection}
      loading={loading}
      error={error}
    >
      <SectionBand
        title="Attendance risk"
        question="Which teams are driving overtime and exceptions?"
        loading={loading}
        stats={[
          { label: "OT hours", value: formatCompact(totalOt) },
          { label: "Exceptions", value: formatCompact(Number(data?.timecard_exceptions ?? totalEx)) },
          { label: "Avg hours", value: formatCompact(Number(data?.avg_hours_per_period ?? 0)) },
          { label: "FMLA", value: formatCompact(Number(data?.fmla_approved ?? 0)) },
        ]}
      >
        <AreaSeriesChart
          wide
          tone="amber"
          eyebrow="Capacity"
          title="Overtime trend"
          data={otMonthly}
          dataKey="overtime_hours"
          name="Overtime hours"
          color="#fbbf24"
          loading={loading}
          controls={[
            {
              kind: "select",
              label: "Pay group",
              value: otPaygroup,
              options: paygroupOptions,
              onChange: setOtPaygroup,
            },
          ]}
          metrics={[
            { value: "overtime_hours", label: "OT hours" },
            { value: "avg_hours", label: "Avg hours" },
          ]}
        />
        <AreaSeriesChart
          wide
          tone="rose"
          eyebrow="Compliance"
          title="Exception trend"
          data={exceptionMonthly}
          dataKey="exception_count"
          name="Exceptions"
          color="#f87171"
          loading={loading}
          controls={[
            {
              kind: "select",
              label: "Pay group",
              value: exceptionPaygroup,
              options: paygroupOptions,
              onChange: setExceptionPaygroup,
            },
          ]}
        />
        <CategoryBarChart
          wide
          tone="amber"
          eyebrow="Hotspots"
          title="Overtime by department"
          data={departments}
          categoryKey="department_name"
          valueKey="total_overtime_hours"
          name="OT hours"
          horizontal
          color="#fbbf24"
          loading={loading}
          topNControl
        />
      </SectionBand>
    </PageShell>
  );
}
