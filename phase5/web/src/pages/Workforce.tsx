import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { CategoryBarChart, DualBarSeriesChart } from "../components/SimpleCharts";
import { PageShell } from "../components/PageShell";
import { SectionBand } from "../components/SectionBand";
import { usePeriodRange } from "../hooks/usePeriodRange";
import { formatCompact, truncateLabel } from "../utils/format";

type MoveRow = { period: string; hires?: number; terminations?: number };
type NamedCount = Record<string, string | number>;

export function WorkforcePage() {
  const { selection, setSelection } = usePeriodRange();
  const [family, setFamily] = useState("all");
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    setData(null);
    api
      .workforce(selection, controller.signal)
      .then((payload) => setData(payload))
      .catch((err: Error) => {
        if (err.name === "AbortError") return;
        setError(err.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [selection]);

  const families =
    (data?.filters as { job_families?: Array<{ id: string; name: string }> } | undefined)?.job_families ??
    [];
  const familyOptions = useMemo(
    () => [
      { value: "all", label: "All job families" },
      ...families.map((jf) => ({ value: jf.id, label: truncateLabel(jf.name, 28) })),
    ],
    [families],
  );

  const moves = useMemo((): MoveRow[] => {
    if (family === "all") return (data?.workforce_moves as MoveRow[] | undefined) ?? [];
    const byFamily = data?.workforce_moves_by_job_family as Record<string, MoveRow[]> | undefined;
    return byFamily?.[family] ?? [];
  }, [data, family]);

  const hiresByFamily = useMemo((): NamedCount[] => {
    return ((data?.hires_by_job_family as NamedCount[] | undefined) ?? []).map((row) => ({
      ...row,
      job_family_name: truncateLabel(String(row.job_family_name ?? ""), 18),
    }));
  }, [data?.hires_by_job_family]);

  const headcount = useMemo((): NamedCount[] => {
    return ((data?.headcount_by_job_family as NamedCount[] | undefined) ?? []).map((row) => ({
      ...row,
      job_family_name: truncateLabel(String(row.job_family_name ?? ""), 18),
    }));
  }, [data?.headcount_by_job_family]);

  const vacancies = useMemo((): NamedCount[] => {
    return ((data?.vacancies_top10 as NamedCount[] | undefined) ?? []).map((row) => ({
      ...row,
      department_name: truncateLabel(String(row.department_name ?? ""), 18),
    }));
  }, [data?.vacancies_top10]);

  const totalHires = moves.reduce((sum, row) => sum + Number(row.hires ?? 0), 0);
  const totalExits = moves.reduce((sum, row) => sum + Number(row.terminations ?? 0), 0);
  const openVacancies = vacancies.reduce(
    (sum, row) => sum + Number(row.vacant_position_count ?? 0),
    0,
  );
  const net = totalHires - totalExits;

  return (
    <PageShell
      title="Workforce"
      selection={selection}
      onSelectionChange={setSelection}
      loading={loading}
      error={error}
    >
      <SectionBand
        title="Movement & openings"
        question="Where are we understaffed, and which families are moving?"
        loading={loading}
        stats={[
          { label: "Hires", value: formatCompact(totalHires) },
          { label: "Exits", value: formatCompact(totalExits) },
          { label: "Open roles", value: formatCompact(openVacancies) },
          { label: "Net", value: `${net >= 0 ? "+" : ""}${formatCompact(net)}` },
        ]}
      >
        <div className="chart-wide">
          <DualBarSeriesChart
            wide
            tone="emerald"
            eyebrow="Flow"
            title="Hires vs exits"
            data={moves}
            leftKey="hires"
            rightKey="terminations"
            leftName="Hires"
            rightName="Exits"
            loading={loading}
            controls={[
              {
                kind: "select",
                label: "Job family",
                value: family,
                options: familyOptions,
                onChange: setFamily,
              },
            ]}
            takeaway={`Net ${net >= 0 ? "+" : ""}${formatCompact(net)}`}
          />
        </div>
        <CategoryBarChart
          tone="emerald"
          eyebrow="Hiring"
          title="Hiring by family"
          data={hiresByFamily}
          categoryKey="job_family_name"
          valueKey="hires"
          name="Hires"
          horizontal
          color="#34d399"
          loading={loading}
        />
        <CategoryBarChart
          tone="blue"
          eyebrow="Snapshot"
          title="Headcount by family"
          data={headcount}
          categoryKey="job_family_name"
          valueKey="active_employees"
          name="Active"
          horizontal
          color="#60a5fa"
          loading={loading}
        />
        <CategoryBarChart
          wide
          tone="amber"
          eyebrow="Openings"
          title="Vacancy hotspots"
          data={vacancies}
          categoryKey="department_name"
          valueKey="vacant_position_count"
          name="Vacancies"
          horizontal
          color="#fbbf24"
          loading={loading}
        />
      </SectionBand>
    </PageShell>
  );
}
