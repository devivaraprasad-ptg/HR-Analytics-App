export type ChartFilterOption = {
  value: string;
  label: string;
};

type Props = {
  label: string;
  value: string;
  options: ChartFilterOption[];
  onChange: (value: string) => void;
};

export function ChartFilterSelect({ label, value, options, onChange }: Props) {
  if (!options.length) return null;
  return (
    <label className="chart-filter">
      <span>{label}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}
