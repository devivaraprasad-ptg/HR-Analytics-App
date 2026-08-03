type Props = {
  values: number[];
  stroke?: string;
  fill?: string;
  positiveIsGood?: boolean;
};

/** Compact stock-style sparkline for KPI tiles. */
export function Sparkline({ values, stroke = "#3b82f6", fill }: Props) {
  if (!values.length) return null;
  const w = 120;
  const h = 28;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const points = values.map((v, i) => {
    const x = values.length === 1 ? w / 2 : (i / (values.length - 1)) * w;
    const y = h - ((v - min) / range) * (h - 4) - 2;
    return `${x},${y}`;
  });
  const line = points.join(" ");
  const area = `0,${h} ${line} ${w},${h}`;
  const areaFill = fill ?? `${stroke}33`;

  return (
    <svg className="sparkline" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" aria-hidden>
      <polyline points={area} fill={areaFill} stroke="none" />
      <polyline
        points={line}
        fill="none"
        stroke={stroke}
        strokeWidth="1.75"
        strokeLinejoin="round"
        strokeLinecap="round"
      />
    </svg>
  );
}
