import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { CategoryBarChart } from "../components/SimpleCharts";
import { PageShell } from "../components/PageShell";
import { SectionBand } from "../components/SectionBand";
import { usePeriodRange } from "../hooks/usePeriodRange";
import { formatCurrency, formatCompact, truncateLabel } from "../utils/format";

type FilterOption = { id: string; name: string };

export function CompensationPage() {
  const { selection, setSelection } = usePeriodRange();
  const [jobFamily, setJobFamily] = useState("all");
  const [department, setDepartment] = useState("all");
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    api
      .compensation(
        selection,
        {
          job_family_id: jobFamily,
          department_id: department,
        },
        controller.signal,
      )
      .then((payload) => setData(payload))
      .catch((err: Error) => {
        if (err.name === "AbortError") return;
        setError(err.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [selection, jobFamily, department]);

  const families =
    (data?.filters as { job_families?: FilterOption[] } | undefined)?.job_families ?? [];
  const departments =
    (data?.filters as { departments?: FilterOption[] } | undefined)?.departments ?? [];

  const familyOptions = useMemo(
    () => [
      { value: "all", label: "All job families" },
      ...families.map((jf) => ({
        value: jf.id,
        label: truncateLabel(jf.name, 28),
      })),
    ],
    [families],
  );

  const departmentOptions = useMemo(
    () => [
      { value: "all", label: "All departments" },
      ...departments.map((d) => ({
        value: d.id,
        label: truncateLabel(d.name, 28),
      })),
    ],
    [departments],
  );

  const salary = (data?.salary_by_grade as Array<Record<string, string | number>>) ?? [];
  const variance = useMemo(
    () =>
      ((data?.compensation_variance as Array<Record<string, string | number>>) ?? []).map((row) => ({
        label: truncateLabel(`${row.department_name} · ${row.grade_name}`, 24),
        salary_range: Number(row.salary_range ?? 0),
        avg_salary: Number(row.avg_salary ?? 0),
        employee_count: Number(row.employee_count ?? 0),
      })),
    [data?.compensation_variance],
  );

  const maxGrade = salary.length
    ? salary.reduce((best, row) =>
        Number(row.avg_base_salary ?? 0) > Number(best.avg_base_salary ?? 0) ? row : best,
      )
    : null;
  const widest = variance[0];
  const payChanges = Number(data?.salary_changes ?? 0);
  const snapshotNote =
    typeof data?.snapshot_note === "string"
      ? data.snapshot_note
      : "Pay by grade and compression are current snapshots; the selected period applies to the pay-change count.";

  return (
    <PageShell
      title="Compensation"
      selection={selection}
      onSelectionChange={setSelection}
      loading={loading}
      error={error}
      note={<p className="page-note">{snapshotNote}</p>}
    >
      <SectionBand
        title="Pay structure"
        question="Where is pay compressed or out of band?"
        loading={loading}
        stats={[
          { label: "Pay changes", value: formatCompact(payChanges) },
          {
            label: "Top avg",
            value: maxGrade ? formatCurrency(Number(maxGrade.avg_base_salary ?? 0)) : "—",
          },
          { label: "Spread flag", value: widest ? formatCurrency(widest.salary_range) : "—" },
          { label: "Grades", value: formatCompact(salary.length) },
        ]}
      >
        <CategoryBarChart
          wide
          tone="violet"
          eyebrow="Benchmarks"
          title="Pay by grade"
          data={salary}
          categoryKey="grade_name"
          valueKey="avg_base_salary"
          name="Avg salary"
          money
          color="#a78bfa"
          loading={loading}
          controls={[
            {
              kind: "select",
              label: "Job family",
              value: jobFamily,
              options: familyOptions,
              onChange: setJobFamily,
            },
          ]}
          valueKeys={[
            { value: "avg_base_salary", label: "Avg salary", money: true },
            { value: "employee_count", label: "Headcount" },
          ]}
        />
        <CategoryBarChart
          wide
          tone="amber"
          eyebrow="Compression"
          title="Widest pay ranges"
          data={variance}
          categoryKey="label"
          valueKey="salary_range"
          name="Range"
          horizontal
          money
          color="#fbbf24"
          loading={loading}
          topNControl
          controls={[
            {
              kind: "select",
              label: "Department",
              value: department,
              options: departmentOptions,
              onChange: setDepartment,
            },
          ]}
          valueKeys={[
            { value: "salary_range", label: "Range", money: true },
            { value: "avg_salary", label: "Avg pay", money: true },
          ]}
        />
      </SectionBand>
    </PageShell>
  );
}
