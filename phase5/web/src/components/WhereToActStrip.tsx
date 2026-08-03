import { Link } from "react-router-dom";
import { formatCompact } from "../utils/format";

export type WhereToActProps = {
  fillTotal: number | null | undefined;
  fillDepartment: string | null | undefined;
  fillDeptVacancies: number | null | undefined;
  loadDepartment: string | null | undefined;
  loadHours: number | null | undefined;
  /** One-line capacity why (department / driver). */
  loadWhy?: string | null;
  spanCount: number | null | undefined;
  /** Fixed company span rule used for the overview signal (not a live control). */
  spanRule: number;
  lagGap: number | null | undefined;
  activeHeadcount: number | null | undefined;
  latestPaid: number | null | undefined;
  loading?: boolean;
};

type CardProps = {
  eyebrow: string;
  value: string;
  detail: string;
  to: string;
  cta: string;
  tone?: "emerald" | "amber" | "rose" | "blue";
};

function ActCard({ eyebrow, value, detail, to, cta, tone = "blue" }: CardProps) {
  return (
    <article className={`act-card act-card-${tone}`}>
      <div className="act-card-top">
        <span className="act-card-eyebrow">{eyebrow}</span>
      </div>
      <strong className="act-card-value">{value}</strong>
      <p className="act-card-detail">{detail}</p>
      <Link className="act-card-cta" to={to}>
        {cta}
      </Link>
    </article>
  );
}

export function WhereToActStrip({
  fillTotal,
  fillDepartment,
  fillDeptVacancies,
  loadDepartment,
  loadHours,
  loadWhy,
  spanCount,
  spanRule,
  lagGap,
  activeHeadcount,
  latestPaid,
  loading,
}: WhereToActProps) {
  if (loading) {
    return (
      <section className="where-to-act" aria-busy>
        <h3 className="where-to-act-title">Where to act</h3>
        <p className="section-band-question">Where should leaders focus first?</p>
        <div className="where-to-act-grid">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="act-card act-card-skel" />
          ))}
        </div>
      </section>
    );
  }

  return (
    <section className="where-to-act">
      <h3 className="where-to-act-title">Where to act</h3>
      <p className="section-band-question">Where should leaders focus first?</p>
      <div className="where-to-act-grid">
        <ActCard
          tone="emerald"
          eyebrow="Open vacancies"
          value={formatCompact(fillTotal)}
          detail={
            fillDepartment
              ? `${fillDepartment} · ${formatCompact(fillDeptVacancies)} opens`
              : "Positions marked vacant"
          }
          to="/workforce"
          cta="Workforce →"
        />
        <ActCard
          tone="amber"
          eyebrow="OT hotspot"
          value={formatCompact(loadHours)}
          detail={
            loadWhy
              ? loadWhy
              : loadDepartment
                ? `${loadDepartment} overtime hours`
                : "Highest overtime department"
          }
          to="/time"
          cta="Time →"
        />
        <ActCard
          tone="rose"
          eyebrow="Overloaded managers"
          value={formatCompact(spanCount)}
          detail={`More than ${spanRule} direct reports`}
          to="/organization"
          cta="Organization →"
        />
        <ActCard
          tone="blue"
          eyebrow="Coverage gap"
          value={formatCompact(lagGap)}
          detail={`Active ${formatCompact(activeHeadcount)} · Paid ${formatCompact(latestPaid)}`}
          to="/payroll"
          cta="Payroll →"
        />
      </div>
    </section>
  );
}
