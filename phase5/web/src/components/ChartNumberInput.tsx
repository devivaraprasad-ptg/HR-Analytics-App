type Props = {
  label: string;
  value: number;
  min?: number;
  max?: number;
  onChange: (value: number) => void;
};

/** Compact numeric filter for Top N / span threshold. */
export function ChartNumberInput({ label, value, min = 1, max = 99, onChange }: Props) {
  return (
    <label className="chart-filter chart-filter-number">
      <span>{label}</span>
      <input
        type="number"
        min={min}
        max={max}
        value={value}
        onChange={(event) => {
          const next = Number(event.target.value);
          if (Number.isNaN(next)) return;
          onChange(Math.max(min, Math.min(max, Math.round(next))));
        }}
      />
    </label>
  );
}
