type TooltipItem = {
  name?: string;
  value?: number | string;
  color?: string;
  dataKey?: string | number;
  payload?: Record<string, unknown>;
};

type Props = {
  active?: boolean;
  label?: string | number;
  payload?: TooltipItem[];
  formatters?: Record<string, (value: number) => string>;
  titleKey?: string;
};

export function ChartTooltip({ active, label, payload, formatters = {}, titleKey }: Props) {
  if (!active || !payload?.length) return null;
  const titleFromPayload =
    titleKey && payload[0]?.payload ? String(payload[0].payload[titleKey] ?? label ?? "") : undefined;
  const title = titleFromPayload || String(label ?? "");

  return (
    <div className="chart-tooltip">
      <p className="chart-tooltip-label">{title}</p>
      <ul>
        {payload.map((item) => {
          const key = String(item.dataKey ?? item.name ?? "");
          const raw = typeof item.value === "number" ? item.value : Number(item.value);
          const display = formatters[key]
            ? formatters[key](raw)
            : Number.isFinite(raw)
              ? raw.toLocaleString()
              : String(item.value ?? "—");
          return (
            <li key={key}>
              <span className="swatch" style={{ background: item.color }} />
              <span className="item-name">{item.name}</span>
              <strong>{display}</strong>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

