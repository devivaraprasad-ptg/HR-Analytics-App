import type { ChartFilterOption } from "./ChartFilterSelect";
import { ChartFilterSelect } from "./ChartFilterSelect";

type Props = {
  label: string;
  value: string;
  options: ChartFilterOption[];
  onChange: (value: string) => void;
};

/** Compact segment control for switching metrics or compare modes. */
export function SegmentControl({ label, value, options, onChange }: Props) {
  return (
    <div className="segment-control" role="group" aria-label={label}>
      <span className="segment-label">{label}</span>
      <div className="segment-options">
        {options.map((opt) => (
          <button
            key={opt.value}
            type="button"
            className={opt.value === value ? "segment-btn active" : "segment-btn"}
            onClick={() => onChange(opt.value)}
          >
            {opt.label}
          </button>
        ))}
      </div>
    </div>
  );
}

type ToolbarProps = {
  children: React.ReactNode;
  more?: React.ReactNode;
};

export function ChartToolbar({ children, more }: ToolbarProps) {
  return (
    <div className="chart-toolbar-wrap">
      <div className="chart-toolbar">{children}</div>
      {more ? (
        <details className="chart-more">
          <summary>More</summary>
          <div className="chart-toolbar chart-toolbar-more">{more}</div>
        </details>
      ) : null}
    </div>
  );
}

export function ChartSearch({
  value,
  onChange,
  placeholder = "Type to find…",
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}) {
  return (
    <label className="chart-search">
      <span className="segment-label">Find</span>
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
      />
    </label>
  );
}

export { ChartFilterSelect };
export type { ChartFilterOption };
