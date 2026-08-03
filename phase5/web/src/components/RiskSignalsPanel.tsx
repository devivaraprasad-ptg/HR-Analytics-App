import { useMemo, useState } from "react";
import type { RiskSignalBlock } from "../types/metrics";
import { formatCompact, truncateLabel } from "../utils/format";
import { SegmentControl } from "./ChartControls";
import { AreaSeriesChart, CategoryBarChart } from "./SimpleCharts";
import { SignalPanel } from "./SignalPanel";

type ViewMode = "list" | "chart" | "graph";

type TrendPoint = {
  period: string;
  overtime_hours?: number;
  exception_count?: number;
};

type Props = {
  capacity?: RiskSignalBlock | null;
  compliance?: RiskSignalBlock | null;
  capacitySeries?: TrendPoint[];
  complianceSeries?: TrendPoint[];
  loading?: boolean;
  selectedPeriod?: string | null;
  onPeriodSelect?: (period: string) => void;
};

const VIEW_OPTIONS = [
  { value: "list", label: "List" },
  { value: "chart", label: "Chart" },
  { value: "graph", label: "Graph" },
];

function viewSegment(view: ViewMode, setView: (v: ViewMode) => void) {
  return {
    kind: "segment" as const,
    label: "View",
    value: view,
    options: VIEW_OPTIONS,
    onChange: (value: string) => setView(value as ViewMode),
  };
}

function HotspotTable({
  block,
  metric,
}: {
  block: RiskSignalBlock;
  metric: "overtime_hours" | "exception_count";
}) {
  const rows = block.hotspots;
  if (!rows.length) {
    return <p className="chart-empty-inline">No department hotspot in this window.</p>;
  }

  return (
    <div className="risk-table-wrap risk-table-in-panel">
      <table className="risk-table">
        <thead>
          <tr>
            <th>Department</th>
            <th>{metric === "overtime_hours" ? "OT hours" : "Exceptions"}</th>
            <th>Share</th>
            {metric === "overtime_hours" ? <th>Vacancies</th> : null}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.department_id ?? row.department_name}`}>
              <td>{row.department_name}</td>
              <td>
                {formatCompact(
                  metric === "overtime_hours" ? row.overtime_hours : row.exception_count,
                )}
              </td>
              <td>{row.share_pct != null ? `${row.share_pct}%` : "—"}</td>
              {metric === "overtime_hours" ? (
                <td>
                  {row.vacant_positions != null ? formatCompact(row.vacant_positions) : "—"}
                </td>
              ) : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CapacityPanels({
  block,
  series,
  loading,
  selectedPeriod,
  onPeriodSelect,
}: {
  block: RiskSignalBlock;
  series: TrendPoint[];
  loading?: boolean;
  selectedPeriod?: string | null;
  onPeriodSelect?: (period: string) => void;
}) {
  const [view, setView] = useState<ViewMode>("chart");
  const chartData = useMemo(
    () =>
      block.hotspots.map((row) => ({
        short_name: truncateLabel(row.department_name, 20),
        overtime_hours: Number(row.overtime_hours ?? 0),
        department_share: Number(row.share_pct ?? 0),
      })),
    [block.hotspots],
  );
  const controls = [viewSegment(view, setView)];

  if (view === "list") {
    return (
      <SignalPanel
        tone="amber"
        eyebrow="Capacity"
        title="Overtime by department"
        loading={loading}
        empty={!loading && !block.hotspots.length}
        filters={<SegmentControl label="View" value={view} options={VIEW_OPTIONS} onChange={(v) => setView(v as ViewMode)} />}
        height={280}
      >
        <HotspotTable block={block} metric="overtime_hours" />
      </SignalPanel>
    );
  }

  if (view === "graph") {
    return (
      <AreaSeriesChart
        tone="amber"
        eyebrow="Capacity"
        title="Overtime hours"
        data={series}
        dataKey="overtime_hours"
        name="Overtime hours"
        color="#fbbf24"
        loading={loading}
        controls={controls}
        selectedPeriod={selectedPeriod}
        onPeriodSelect={onPeriodSelect}
      />
    );
  }

  return (
    <CategoryBarChart
      tone="amber"
      eyebrow="Capacity"
      title="Overtime by department"
      data={chartData}
      categoryKey="short_name"
      valueKey="overtime_hours"
      name="Overtime hours"
      horizontal
      color="#fbbf24"
      loading={loading}
      topNControl
      controls={controls}
      valueKeys={[
        { value: "overtime_hours", label: "OT hours" },
        { value: "department_share", label: "Share of OT %", percent: true },
      ]}
    />
  );
}

function CompliancePanels({
  block,
  series,
  loading,
}: {
  block: RiskSignalBlock;
  series: TrendPoint[];
  loading?: boolean;
}) {
  const [view, setView] = useState<ViewMode>("chart");
  const chartData = useMemo(
    () =>
      block.hotspots.map((row) => ({
        short_name: truncateLabel(row.department_name, 20),
        exception_count: Number(row.exception_count ?? 0),
        department_share: Number(row.share_pct ?? 0),
      })),
    [block.hotspots],
  );
  const controls = [viewSegment(view, setView)];

  if (view === "list") {
    return (
      <SignalPanel
        tone="rose"
        eyebrow="Compliance"
        title="Exceptions by department"
        loading={loading}
        empty={!loading && !block.hotspots.length}
        filters={<SegmentControl label="View" value={view} options={VIEW_OPTIONS} onChange={(v) => setView(v as ViewMode)} />}
        height={280}
      >
        <HotspotTable block={block} metric="exception_count" />
      </SignalPanel>
    );
  }

  if (view === "graph") {
    return (
      <AreaSeriesChart
        tone="rose"
        eyebrow="Compliance"
        title="Timecard exceptions"
        data={series}
        dataKey="exception_count"
        name="Exceptions"
        color="#f87171"
        loading={loading}
        controls={controls}
      />
    );
  }

  return (
    <CategoryBarChart
      tone="rose"
      eyebrow="Compliance"
      title="Exceptions by department"
      data={chartData}
      categoryKey="short_name"
      valueKey="exception_count"
      name="Exceptions"
      horizontal
      color="#f87171"
      loading={loading}
      topNControl
      controls={controls}
      valueKeys={[
        { value: "exception_count", label: "Exceptions" },
        { value: "department_share", label: "Share %", percent: true },
      ]}
    />
  );
}

export function RiskSignalsPanel({
  capacity,
  compliance,
  capacitySeries = [],
  complianceSeries = [],
  loading,
  selectedPeriod,
  onPeriodSelect,
}: Props) {
  if (!loading && !capacity && !compliance) return null;

  return (
    <>
      {capacity || loading ? (
        <CapacityPanels
          block={
            capacity ?? {
              label: "Capacity",
              metric: "overtime_hours",
              hotspots: [],
              why: [],
              consequences: [],
            }
          }
          series={capacitySeries}
          loading={loading}
          selectedPeriod={selectedPeriod}
          onPeriodSelect={onPeriodSelect}
        />
      ) : null}
      {compliance || loading ? (
        <CompliancePanels
          block={
            compliance ?? {
              label: "Compliance",
              metric: "exception_count",
              hotspots: [],
              why: [],
              consequences: [],
            }
          }
          series={complianceSeries}
          loading={loading}
        />
      ) : null}
    </>
  );
}
