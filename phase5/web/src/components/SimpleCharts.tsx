import { useMemo, useState, type ReactNode } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useChartPalette } from "../theme/ThemeContext";
import { formatCompact, formatCurrency, withDisplayPeriod } from "../utils/format";
import {
  ChartFilterSelect,
  ChartToolbar,
  SegmentControl,
  type ChartFilterOption,
} from "./ChartControls";
import { ChartNumberInput } from "./ChartNumberInput";
import { ChartTooltip } from "./ChartTooltip";
import { SignalPanel, type SignalTone } from "./SignalPanel";

const ANIM = { animationDuration: 550, animationEasing: "ease-out" as const };
const TOP_N_DEFAULT = 8;
const TOP_N_MIN = 3;
const TOP_N_MAX = 24;
const DARK_AXIS = {
  fill: "rgba(232, 238, 249, 0.65)",
  fontSize: 11,
  fontFamily: "Inter, Segoe UI, system-ui, sans-serif",
};
const DARK_GRID = "rgba(96, 165, 250, 0.12)";

export type ChartControl =
  | {
      kind: "select";
      label: string;
      value: string;
      options: ChartFilterOption[];
      onChange: (value: string) => void;
    }
  | {
      kind: "segment";
      label: string;
      value: string;
      options: ChartFilterOption[];
      onChange: (value: string) => void;
    }
  | {
      kind: "number";
      label: string;
      value: number;
      min?: number;
      max?: number;
      onChange: (value: number) => void;
    };

type MetricOption = { value: string; label: string; money?: boolean; percent?: boolean };

type SeriesRow = { period: string; [key: string]: string | number };

type ShellProps = {
  title: string;
  takeaway?: string;
  loading?: boolean;
  empty?: boolean;
  wide?: boolean;
  controls?: ChartControl[];
  tone?: SignalTone;
  eyebrow?: string;
  axisLeft?: string;
  axisRight?: string;
  height?: number;
  children: ReactNode;
};

function controlNode(c: ChartControl, i: number) {
  if (c.kind === "select") {
    return (
      <ChartFilterSelect
        key={`${c.label}-${i}`}
        label={c.label}
        value={c.value}
        options={c.options}
        onChange={c.onChange}
      />
    );
  }
  if (c.kind === "number") {
    return (
      <ChartNumberInput
        key={`${c.label}-${i}`}
        label={c.label}
        value={c.value}
        min={c.min}
        max={c.max}
        onChange={c.onChange}
      />
    );
  }
  return (
    <SegmentControl
      key={`${c.label}-${i}`}
      label={c.label}
      value={c.value}
      options={c.options}
      onChange={c.onChange}
    />
  );
}

function ChartPanel({
  title,
  takeaway,
  loading,
  empty,
  wide,
  controls,
  tone = "blue",
  eyebrow,
  axisLeft,
  axisRight,
  height,
  children,
}: ShellProps) {
  return (
    <SignalPanel
      tone={tone}
      title={title}
      eyebrow={eyebrow ?? "Signal"}
      takeaway={takeaway}
      filters={controls?.length ? <ChartToolbar>{controls.map(controlNode)}</ChartToolbar> : undefined}
      loading={loading}
      empty={empty}
      wide={wide}
      axisLeft={axisLeft}
      axisRight={axisRight}
      height={height}
    >
      {children}
    </SignalPanel>
  );
}

type AreaSeriesProps = {
  title: string;
  data: SeriesRow[];
  dataKey: string;
  name: string;
  loading?: boolean;
  color?: string;
  money?: boolean;
  wide?: boolean;
  controls?: ChartControl[];
  metrics?: MetricOption[];
  takeaway?: string;
  tone?: SignalTone;
  eyebrow?: string;
  height?: number;
  selectedPeriod?: string | null;
  onPeriodSelect?: (period: string) => void;
};

export function AreaSeriesChart({
  title,
  data,
  dataKey,
  name,
  loading,
  color,
  money,
  wide,
  controls,
  metrics,
  takeaway,
  tone,
  eyebrow,
  height = 280,
  selectedPeriod,
  onPeriodSelect,
}: AreaSeriesProps) {
  const palette = useChartPalette();
  const [metric, setMetric] = useState(dataKey);
  const active = metrics?.find((m) => m.value === metric) ?? {
    value: dataKey,
    label: name,
    money,
  };
  const rows = withDisplayPeriod(data);
  const formatter = active.money ? formatCurrency : formatCompact;
  const stroke = color ?? palette.accent;
  const gradientId = `fill-${active.value}-${title.replace(/\s/g, "")}`;

  const extraControls: ChartControl[] = [
    ...(controls ?? []),
    ...(metrics && metrics.length > 1
      ? [
          {
            kind: "segment" as const,
            label: "Metric",
            value: active.value,
            options: metrics.map((m) => ({ value: m.value, label: m.label })),
            onChange: setMetric,
          },
        ]
      : []),
  ];

  return (
    <ChartPanel
      title={title}
      takeaway={takeaway}
      loading={loading}
      empty={!rows.length}
      wide={wide}
      controls={extraControls}
      tone={tone}
      eyebrow={eyebrow}
      axisLeft={active.money ? "Amount" : "Count"}
      axisRight="Period"
      height={height}
    >
      <ResponsiveContainer width="100%" height={height - 20}>
        <AreaChart
          data={rows}
          margin={{ top: 10, right: 12, left: 4, bottom: 4 }}
          onClick={(state) => {
            const period = (state?.activePayload?.[0]?.payload as { period?: string } | undefined)
              ?.period;
            if (period && onPeriodSelect) onPeriodSelect(period);
          }}
          style={{ cursor: onPeriodSelect ? "pointer" : undefined }}
        >
          <defs>
            <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={stroke} stopOpacity={0.35} />
              <stop offset="100%" stopColor={stroke} stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke={DARK_GRID} strokeDasharray="4 6" vertical={false} />
          <XAxis dataKey="label" tick={DARK_AXIS} axisLine={false} tickLine={false} dy={6} />
          <YAxis tick={DARK_AXIS} axisLine={false} tickLine={false} width={48} tickFormatter={formatter} />
          <Tooltip cursor={false} content={<ChartTooltip formatters={{ [active.value]: formatter }} />} />
          <Area
            type="monotone"
            dataKey={active.value}
            name={active.label}
            stroke={stroke}
            fill={`url(#${gradientId})`}
            strokeWidth={2.5}
            activeDot={{
              r: 5,
              fill: selectedPeriod ? "#93c5fd" : "#e8eef9",
              strokeWidth: 0,
            }}
            {...ANIM}
          />
        </AreaChart>
      </ResponsiveContainer>
    </ChartPanel>
  );
}

type DualBarProps = {
  title: string;
  data: SeriesRow[];
  leftKey: string;
  rightKey: string;
  leftName: string;
  rightName: string;
  loading?: boolean;
  wide?: boolean;
  controls?: ChartControl[];
  takeaway?: string;
  tone?: SignalTone;
  eyebrow?: string;
};

export function DualBarSeriesChart({
  title,
  data,
  leftKey,
  rightKey,
  leftName,
  rightName,
  loading,
  wide,
  controls,
  takeaway,
  tone,
  eyebrow,
}: DualBarProps) {
  const palette = useChartPalette();
  const [mode, setMode] = useState<"both" | "left" | "right">("both");
  const rows = useMemo(() => withDisplayPeriod(data), [data]);

  const modeControls: ChartControl[] = [
    ...(controls ?? []),
    {
      kind: "segment",
      label: "Compare",
      value: mode,
      options: [
        { value: "both", label: "Both" },
        { value: "left", label: leftName },
        { value: "right", label: rightName },
      ],
      onChange: (v) => setMode(v as typeof mode),
    },
  ];

  return (
    <ChartPanel
      title={title}
      takeaway={takeaway}
      loading={loading}
      empty={!rows.length}
      wide={wide}
      controls={modeControls}
      tone={tone}
      eyebrow={eyebrow}
      axisLeft="Count"
      axisRight="Period"
    >
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={rows} margin={{ top: 10, right: 12, left: 4, bottom: 4 }} barGap={4}>
          <CartesianGrid stroke={DARK_GRID} strokeDasharray="4 6" vertical={false} />
          <XAxis dataKey="label" tick={DARK_AXIS} axisLine={false} tickLine={false} dy={6} />
          <YAxis tick={DARK_AXIS} axisLine={false} tickLine={false} width={40} tickFormatter={formatCompact} />
          <Tooltip
            cursor={false}
            content={
              <ChartTooltip
                formatters={{
                  [leftKey]: formatCompact,
                  [rightKey]: formatCompact,
                }}
              />
            }
          />
          <Legend iconType="circle" wrapperStyle={{ fontSize: 12, paddingTop: 8 }} />
          {(mode === "both" || mode === "left") && (
            <Bar
              dataKey={leftKey}
              name={leftName}
              fill={palette.success}
              radius={[8, 8, 2, 2]}
              maxBarSize={34}
              {...ANIM}
            />
          )}
          {(mode === "both" || mode === "right") && (
            <Bar
              dataKey={rightKey}
              name={rightName}
              fill={palette.danger}
              radius={[8, 8, 2, 2]}
              maxBarSize={34}
              {...ANIM}
            />
          )}
        </BarChart>
      </ResponsiveContainer>
    </ChartPanel>
  );
}

type CategoryBarProps = {
  title: string;
  data: Array<Record<string, string | number>>;
  categoryKey: string;
  valueKey: string;
  name: string;
  loading?: boolean;
  horizontal?: boolean;
  money?: boolean;
  color?: string;
  wide?: boolean;
  controls?: ChartControl[];
  takeaway?: string;
  /** Show Top N control (3–24). Default off except where designed (e.g. OT departments). */
  topNControl?: boolean;
  valueKeys?: MetricOption[];
  tone?: SignalTone;
  eyebrow?: string;
};

export function CategoryBarChart({
  title,
  data,
  categoryKey,
  valueKey,
  name,
  loading,
  horizontal,
  money,
  color,
  wide,
  controls,
  takeaway,
  topNControl = false,
  valueKeys,
  tone,
  eyebrow,
}: CategoryBarProps) {
  const palette = useChartPalette();
  const [topN, setTopN] = useState(TOP_N_DEFAULT);
  const [metric, setMetric] = useState(valueKey);
  const active = valueKeys?.find((m) => m.value === metric) ?? {
    value: valueKey,
    label: name,
    money,
  };
  const formatter = active.percent
    ? (v: number) => `${v}%`
    : active.money
      ? formatCurrency
      : formatCompact;
  const fill = color ?? palette.accent;

  const filtered = useMemo(() => {
    const rows = [...data].sort(
      (a, b) => Number(b[active.value] ?? 0) - Number(a[active.value] ?? 0),
    );
    if (!topNControl) return rows;
    const limit = Math.max(TOP_N_MIN, Math.min(TOP_N_MAX, topN));
    return rows.slice(0, Math.min(limit, rows.length));
  }, [data, active.value, topN, topNControl]);

  const exploreControls: ChartControl[] = [
    ...(controls ?? []),
    ...(valueKeys && valueKeys.length > 1
      ? [
          {
            kind: "segment" as const,
            label: "Metric",
            value: active.value,
            options: valueKeys.map((m) => ({ value: m.value, label: m.label })),
            onChange: setMetric,
          },
        ]
      : []),
    ...(topNControl
      ? [
          {
            kind: "number" as const,
            label: "Top N",
            value: topN,
            min: TOP_N_MIN,
            max: TOP_N_MAX,
            onChange: setTopN,
          },
        ]
      : []),
  ];

  const height = horizontal ? Math.max(280, filtered.length * 28) : 280;

  return (
    <ChartPanel
      title={title}
      takeaway={takeaway}
      loading={loading}
      empty={!filtered.length}
      wide={wide}
      controls={exploreControls.length ? exploreControls : undefined}
      tone={tone}
      eyebrow={eyebrow}
      axisLeft={active.percent ? "Share %" : active.money ? "Amount" : "Value"}
      axisRight="Category"
      height={height}
    >
      <ResponsiveContainer width="100%" height={Math.max(240, height - 20)}>
        {horizontal ? (
          <BarChart data={filtered} layout="vertical" margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
            <CartesianGrid stroke={DARK_GRID} strokeDasharray="4 6" horizontal={false} />
            <XAxis type="number" tick={DARK_AXIS} axisLine={false} tickLine={false} tickFormatter={formatter} />
            <YAxis
              type="category"
              dataKey={categoryKey}
              width={110}
              tick={DARK_AXIS}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip cursor={false} content={<ChartTooltip formatters={{ [active.value]: formatter }} />} />
            <Bar
              dataKey={active.value}
              name={active.label}
              fill={fill}
              radius={[0, 8, 8, 0]}
              maxBarSize={20}
              {...ANIM}
            />
          </BarChart>
        ) : (
          <BarChart data={filtered} margin={{ top: 10, right: 12, left: 4, bottom: 4 }}>
            <CartesianGrid stroke={DARK_GRID} strokeDasharray="4 6" vertical={false} />
            <XAxis dataKey={categoryKey} tick={DARK_AXIS} axisLine={false} tickLine={false} dy={6} />
            <YAxis tick={DARK_AXIS} axisLine={false} tickLine={false} width={48} tickFormatter={formatter} />
            <Tooltip cursor={false} content={<ChartTooltip formatters={{ [active.value]: formatter }} />} />
            <Bar
              dataKey={active.value}
              name={active.label}
              fill={fill}
              radius={[8, 8, 2, 2]}
              maxBarSize={40}
              {...ANIM}
            />
          </BarChart>
        )}
      </ResponsiveContainer>
    </ChartPanel>
  );
}
