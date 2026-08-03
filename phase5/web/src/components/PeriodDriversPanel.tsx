import type { ReactNode } from "react";
import type { PeriodDriversResponse } from "../types/metrics";
import { formatCompact, formatCurrency, formatHours, formatPeriodLabel } from "../utils/format";

type Props = {
  data: PeriodDriversResponse | null;
  loading?: boolean;
  error?: string | null;
  emptyHint?: string;
};

const TITLE = "Period drivers";
const QUESTION = "What changed versus the prior month?";

function formatDriverValue(id: string, value: number): string {
  if (id === "gross_pay") return formatCurrency(value);
  if (id === "overtime_hours") return formatHours(value);
  return formatCompact(value);
}

function DriversShell({
  children,
  period,
  empty,
}: {
  children: ReactNode;
  period?: ReactNode;
  empty?: boolean;
}) {
  return (
    <section
      className={`period-drivers section-band${empty ? " period-drivers-empty" : ""}`}
    >
      <div className="period-drivers-head">
        <div className="section-band-heading">
          <h3 className="section-band-title">{TITLE}</h3>
          <p className="section-band-question">{QUESTION}</p>
        </div>
        {period}
      </div>
      {children}
    </section>
  );
}

export function PeriodDriversPanel({
  data,
  loading,
  error,
  emptyHint = "Select a month on Gross payroll to inspect drivers.",
}: Props) {
  if (loading) {
    return (
      <DriversShell>
        <p className="period-drivers-hint">Loading drivers…</p>
      </DriversShell>
    );
  }

  if (error) {
    return (
      <DriversShell>
        <p className="period-drivers-hint">{error}</p>
      </DriversShell>
    );
  }

  if (!data) {
    return (
      <DriversShell empty>
        <p className="period-drivers-hint">{emptyHint}</p>
      </DriversShell>
    );
  }

  return (
    <DriversShell
      period={
        <span className="period-drivers-period">
          {formatPeriodLabel(data.period)}
          <span className="muted"> vs {formatPeriodLabel(data.prior_period)}</span>
        </span>
      }
    >
      <div className="driver-cards">
        {data.drivers.map((driver) => {
          const up = driver.delta > 0;
          const down = driver.delta < 0;
          return (
            <article key={driver.id} className="driver-card">
              <span className="driver-card-label">{driver.label}</span>
              <strong className="driver-card-value">
                {formatDriverValue(driver.id, driver.current)}
              </strong>
              <span className={`driver-card-delta ${up ? "up" : down ? "down" : "flat"}`}>
                {up ? "▲" : down ? "▼" : "●"}{" "}
                {formatDriverValue(driver.id, Math.abs(driver.delta))}
              </span>
            </article>
          );
        })}
      </div>

      <div className="period-drivers-split">
        <div className="period-drivers-block">
          <h4>Pay group share</h4>
          {data.by_paygroup.length === 0 ? (
            <p className="period-drivers-hint">No pay-group split</p>
          ) : (
            <ul className="share-list">
              {data.by_paygroup.slice(0, 6).map((row) => (
                <li key={String(row.paygroup_id)}>
                  <div className="share-row">
                    <span>{row.paygroup_id}</span>
                    <strong>{row.share_pct}%</strong>
                  </div>
                  <div className="share-bar-track">
                    <div
                      className="share-bar-fill"
                      style={{ width: `${Math.min(100, row.share_pct)}%` }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="period-drivers-block">
          <h4>Top pay elements</h4>
          {data.top_pay_elements.length === 0 ? (
            <p className="period-drivers-hint">No element detail</p>
          ) : (
            <ul className="element-list">
              {data.top_pay_elements.map((el) => (
                <li key={String(el.code)}>
                  <span className="element-name">{el.description || el.code}</span>
                  <strong>{formatCurrency(el.total_amount)}</strong>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="period-drivers-block">
          <h4>Coverage lag</h4>
          <div className="coverage-grid">
            <div>
              <span className="section-stat-label">Active</span>
              <strong>{formatCompact(data.coverage.active_headcount)}</strong>
            </div>
            <div>
              <span className="section-stat-label">Paid</span>
              <strong>{formatCompact(data.coverage.people_paid)}</strong>
            </div>
            <div>
              <span className="section-stat-label">Gap</span>
              <strong>{formatCompact(data.coverage.gap)}</strong>
            </div>
          </div>
        </div>
      </div>
    </DriversShell>
  );
}
