import type { ReactNode } from "react";
import type { PeriodSelection } from "../types/metrics";
import { PeriodRangeToggle } from "./PeriodRangeToggle";

type Props = {
  title: string;
  selection: PeriodSelection;
  onSelectionChange: (selection: PeriodSelection) => void;
  loading?: boolean;
  error?: string | null;
  note?: ReactNode;
  children: ReactNode;
};

export function PageShell({
  title,
  selection,
  onSelectionChange,
  loading,
  error,
  note,
  children,
}: Props) {
  return (
    <div>
      <header className="page-header">
        <h1 className="page-title">{title}</h1>
        <PeriodRangeToggle value={selection} onChange={onSelectionChange} disabled={loading} />
      </header>

      {error ? <div className="error">{error}</div> : null}
      {note}

      <section className={`page-scope${loading ? " is-loading" : ""}`} aria-busy={loading}>
        <div className="page-scope-body">{children}</div>
      </section>
    </div>
  );
}
