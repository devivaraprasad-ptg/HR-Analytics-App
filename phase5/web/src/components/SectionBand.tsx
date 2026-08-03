import type { ReactNode } from "react";

type Stat = {
  label: string;
  value: string;
};

type Props = {
  title: string;
  /** One executive guiding question for the section. */
  question?: string;
  stats?: Stat[];
  loading?: boolean;
  children: ReactNode;
};

/** Section frame: title, guiding question, summary stats, then charts. */
export function SectionBand({ title, question, stats, loading, children }: Props) {
  return (
    <section className="section-band">
      <div className="section-band-head">
        <div className="section-band-heading">
          <h3 className="section-band-title">{title}</h3>
          {question ? <p className="section-band-question">{question}</p> : null}
        </div>
      </div>
      {stats && stats.length > 0 ? (
        <div className="section-band-stats">
          {stats.map((s) => (
            <div key={s.label} className="section-stat">
              <span className="section-stat-label">{s.label}</span>
              <strong className="section-stat-value">{loading ? "…" : s.value}</strong>
            </div>
          ))}
        </div>
      ) : null}
      <div className="insight-grid">{children}</div>
    </section>
  );
}
