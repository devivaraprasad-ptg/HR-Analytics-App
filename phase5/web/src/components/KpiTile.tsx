import { Sparkline } from "./Sparkline";

export type KpiDeltaTone = "up" | "down" | "flat";

type Props = {
  label: string;
  value: string | number | null | undefined;
  hint?: string;
  loading?: boolean;
  delta?: string;
  deltaTone?: KpiDeltaTone;
  sparkline?: number[];
  sparkColor?: string;
};

export function KpiTile({
  label,
  value,
  hint,
  loading,
  delta,
  deltaTone = "flat",
  sparkline,
  sparkColor,
}: Props) {
  return (
    <article className="panel kpi-tile">
      <div className="kpi-tile-row">
        <p className="kpi-label">{label}</p>
        {delta && !loading ? (
          <span className={`kpi-delta ${deltaTone}`}>{delta}</span>
        ) : null}
      </div>
      <p className="kpi-value">{loading ? "…" : value ?? "—"}</p>
      {hint && !sparkline?.length ? <p className="kpi-hint">{hint}</p> : null}
      {sparkline && sparkline.length > 1 && !loading ? (
        <Sparkline values={sparkline} stroke={sparkColor} />
      ) : null}
    </article>
  );
}
