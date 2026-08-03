import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { PeriodPreset, PeriodSelection } from "../types/metrics";
import { formatPeriodLabel } from "../utils/format";

const PRESETS: Array<{ value: PeriodPreset; label: string }> = [
  { value: "3m", label: "3M" },
  { value: "6m", label: "6M" },
  { value: "12m", label: "12M" },
  { value: "all", label: "All" },
];

type Props = {
  value: PeriodSelection;
  onChange: (value: PeriodSelection) => void;
  disabled?: boolean;
};

export function PeriodRangeToggle({ value, onChange, disabled }: Props) {
  const [periods, setPeriods] = useState<string[]>([]);
  const [customOpen, setCustomOpen] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    api
      .periods(controller.signal)
      .then((payload) => setPeriods(payload.periods ?? []))
      .catch(() => {
        /* presets still work */
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    setCustomOpen(value.mode === "custom");
  }, [value.mode]);

  const indices = useMemo(() => {
    if (!periods.length) return { start: 0, end: 0 };
    if (value.mode === "custom") {
      const s = periods.indexOf(value.start);
      const e = periods.indexOf(value.end);
      return {
        start: s >= 0 ? s : 0,
        end: e >= 0 ? e : periods.length - 1,
      };
    }
    if (value.range === "all") return { start: 0, end: periods.length - 1 };
    const months = value.range === "3m" ? 3 : value.range === "6m" ? 6 : 12;
    const end = periods.length - 1;
    return { start: Math.max(0, end - (months - 1)), end };
  }, [value, periods]);

  const startPeriod = periods[indices.start] ?? "";
  const endPeriod = periods[indices.end] ?? "";
  const activePreset = value.mode === "preset" ? value.range : null;

  const endOptions = useMemo(
    () => periods.slice(indices.start),
    [periods, indices.start],
  );

  const applyMonths = (start: string, end: string) => {
    if (!start || !end) return;
    const s = periods.indexOf(start);
    const e = periods.indexOf(end);
    if (s < 0 || e < 0) return;
    onChange({
      mode: "custom",
      start: periods[Math.min(s, e)],
      end: periods[Math.max(s, e)],
    });
  };

  const rangeHint =
    startPeriod && endPeriod
      ? `${formatPeriodLabel(startPeriod)} – ${formatPeriodLabel(endPeriod)}`
      : null;

  return (
    <div className="period-control">
      <div className="period-control-bar">
        <span className="period-label">Period</span>
        <div className="period-toggle" role="group" aria-label="Period">
          {PRESETS.map((option) => (
            <button
              key={option.value}
              type="button"
              disabled={disabled}
              className={option.value === activePreset ? "period-btn active" : "period-btn"}
              onClick={() => {
                if (disabled) return;
                setCustomOpen(false);
                onChange({ mode: "preset", range: option.value });
              }}
            >
              {option.label}
            </button>
          ))}
          {periods.length > 1 ? (
            <button
              type="button"
              disabled={disabled}
              className={value.mode === "custom" || customOpen ? "period-btn active" : "period-btn"}
              onClick={() => {
                if (disabled) return;
                const next = !customOpen;
                setCustomOpen(next);
                if (next && value.mode !== "custom" && startPeriod && endPeriod) {
                  applyMonths(startPeriod, endPeriod);
                }
                if (!next && value.mode === "custom") {
                  onChange({ mode: "preset", range: "6m" });
                }
              }}
            >
              Custom
            </button>
          ) : null}
        </div>
        {rangeHint && !customOpen ? <p className="period-range-hint">{rangeHint}</p> : null}
      </div>

      {customOpen && periods.length > 1 ? (
        <div className={`period-custom-inline${disabled ? " is-disabled" : ""}`}>
          <label className="period-month-field">
            <span>From</span>
            <select
              value={startPeriod}
              disabled={disabled}
              onChange={(e) => {
                const nextStart = e.target.value;
                const nextEnd =
                  periods.indexOf(endPeriod) < periods.indexOf(nextStart) ? nextStart : endPeriod;
                applyMonths(nextStart, nextEnd);
              }}
            >
              {periods.map((p) => (
                <option key={p} value={p}>
                  {formatPeriodLabel(p)}
                </option>
              ))}
            </select>
          </label>
          <label className="period-month-field">
            <span>To</span>
            <select
              value={endPeriod}
              disabled={disabled}
              onChange={(e) => applyMonths(startPeriod, e.target.value)}
            >
              {endOptions.map((p) => (
                <option key={p} value={p}>
                  {formatPeriodLabel(p)}
                </option>
              ))}
            </select>
          </label>
        </div>
      ) : null}
    </div>
  );
}
