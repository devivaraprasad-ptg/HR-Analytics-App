import type { ReactNode } from "react";

export type SignalTone = "blue" | "emerald" | "amber" | "rose" | "violet";

type Props = {
  eyebrow?: string;
  title: string;
  takeaway?: string;
  tone?: SignalTone;
  axisLeft?: string;
  axisRight?: string;
  filters?: ReactNode;
  loading?: boolean;
  empty?: boolean;
  emptyMessage?: string;
  wide?: boolean;
  height?: number;
  /** Hide eyebrow/title row (e.g. Ask AI page owns the brand outside the panel). */
  hideHead?: boolean;
  children: ReactNode;
};

/**
 * Featured analytics panel inspired by Microsoft Fabric / Power BI premium tiles.
 * Same language as Gross payroll — different tones so sections feel related, not identical.
 */
export function SignalPanel({
  eyebrow = "Signal",
  title,
  takeaway,
  tone = "blue",
  axisLeft,
  axisRight,
  filters,
  loading,
  empty,
  emptyMessage = "No data for this selection.",
  wide,
  height = 300,
  hideHead = false,
  children,
}: Props) {
  const className = [
    "signal-panel",
    `signal-panel--${tone}`,
    wide ? "chart-wide" : "",
    hideHead ? "signal-panel--no-head" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <section className={className}>
      {!hideHead ? (
        <div className="signal-panel-head">
          <div>
            <p className="signal-panel-eyebrow">{eyebrow}</p>
            <h2 className="signal-panel-title">{title}</h2>
          </div>
          <div className="signal-panel-meta">
            {filters}
            {takeaway && !loading && !empty ? (
              <p className="signal-panel-takeaway">{takeaway}</p>
            ) : null}
          </div>
        </div>
      ) : null}

      <div className="signal-panel-body" style={{ minHeight: height }}>
        {loading ? (
          <div className="chart-skeleton dark" aria-hidden>
            <div className="skel-bar" />
            <div className="skel-bar mid" />
            <div className="skel-bar short" />
            <div className="skel-bar" />
          </div>
        ) : null}
        {empty && !loading ? (
          <div className="chart-empty">
            <p>{emptyMessage}</p>
          </div>
        ) : null}
        {!loading && !empty ? (
          <>
            {axisLeft || axisRight ? (
              <div className="signal-axis-labels">
                <span>{axisLeft ?? ""}</span>
                <span>{axisRight ?? ""}</span>
              </div>
            ) : null}
            {children}
          </>
        ) : null}
      </div>
    </section>
  );
}
