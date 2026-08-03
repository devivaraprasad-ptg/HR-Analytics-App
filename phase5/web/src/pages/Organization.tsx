import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import { ChartNumberInput } from "../components/ChartNumberInput";
import { InteractiveTable } from "../components/InteractiveTable";
import { CategoryBarChart } from "../components/SimpleCharts";
import { PageShell } from "../components/PageShell";
import { SectionBand } from "../components/SectionBand";
import { usePeriodRange } from "../hooks/usePeriodRange";
import { formatCompact } from "../utils/format";

const DEFAULT_SPAN = 5;

export function OrganizationPage() {
  const { selection, setSelection } = usePeriodRange();
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [spanThreshold, setSpanThreshold] = useState(DEFAULT_SPAN);
  const [spanUpdating, setSpanUpdating] = useState(false);
  const skipSpanFetch = useRef(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .organization(selection, spanThreshold)
      .then((payload) => {
        if (!cancelled) setData(payload);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selection]);

  useEffect(() => {
    if (skipSpanFetch.current) {
      skipSpanFetch.current = false;
      return;
    }
    let cancelled = false;
    setSpanUpdating(true);
    api
      .organization(selection, spanThreshold)
      .then((payload) => {
        if (cancelled) return;
        setData((prev) =>
          prev
            ? {
                ...prev,
                span_threshold: payload.span_threshold,
                managers_over_span: payload.managers_over_span,
                managers_over_span_list: payload.managers_over_span_list,
              }
            : payload,
        );
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setSpanUpdating(false);
      });
    return () => {
      cancelled = true;
    };
  }, [spanThreshold]);

  const overloaded = (data?.managers_over_span_list as Array<Record<string, unknown>>) ?? [];
  const emptyManagers = (data?.managers_zero_reports_list as Array<Record<string, unknown>>) ?? [];

  const spanBars = useMemo(
    () =>
      overloaded.map((row) => ({
        manager: String(row.manager_employment_id ?? "").replace(/^E0+/, "E"),
        title: String(row.job_title ?? "Manager"),
        reports: Number(row.direct_report_count ?? 0),
      })),
    [overloaded],
  );

  const overloadedCount = Number(data?.managers_over_span ?? overloaded.length);
  const emptyCount = Number(data?.managers_zero_reports ?? emptyManagers.length);

  return (
    <PageShell
      title="Organization"
      selection={selection}
      onSelectionChange={setSelection}
      loading={loading}
      error={error}
      note={
        <div className="page-inline-controls">
          <ChartNumberInput
            label="Managers with more than"
            value={spanThreshold}
            min={3}
            max={15}
            onChange={setSpanThreshold}
          />
          <span className="inline-control-hint">direct reports</span>
          {spanUpdating ? <span className="inline-updating">Updating…</span> : null}
        </div>
      }
    >
      <SectionBand
        title="Span & structure"
        question="Where is management load concentrated?"
        loading={loading}
        stats={[
          { label: "Overloaded managers", value: formatCompact(overloadedCount) },
          { label: "Empty seats", value: formatCompact(emptyCount) },
          { label: "Peak reports", value: spanBars[0] ? formatCompact(spanBars[0].reports) : "—" },
          { label: "Listed overloaded", value: formatCompact(overloaded.length) },
        ]}
      >
        <CategoryBarChart
          wide
          tone="amber"
          eyebrow="Span"
          title="Largest spans of control"
          data={spanBars}
          categoryKey="manager"
          valueKey="reports"
          name="Reports"
          horizontal
          color="#fbbf24"
          loading={loading || spanUpdating}
          takeaway={
            spanBars[0] ? `Peak: ${formatCompact(spanBars[0].reports)} reports` : undefined
          }
        />
        <InteractiveTable
          wide
          tone="rose"
          eyebrow="Gaps"
          title="Empty manager roles"
          columns={[
            { key: "manager_employment_id", label: "Manager" },
            { key: "job_title", label: "Title" },
            { key: "direct_report_count", label: "Reports" },
          ]}
          rows={emptyManagers}
          loading={loading}
          searchKeys={["manager_employment_id", "job_title"]}
          pageSizeOptions={[8, 16, 32]}
        />
      </SectionBand>
    </PageShell>
  );
}
