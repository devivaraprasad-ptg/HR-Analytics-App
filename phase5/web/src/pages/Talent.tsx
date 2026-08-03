import { useEffect, useState } from "react";
import { api } from "../api/client";
import { EmptyTier2 } from "../components/EmptyTier2";
import { InteractiveTable } from "../components/InteractiveTable";
import { CategoryBarChart } from "../components/SimpleCharts";
import { PageShell } from "../components/PageShell";
import { SectionBand } from "../components/SectionBand";
import { usePeriodRange } from "../hooks/usePeriodRange";
import { formatCompact } from "../utils/format";

export function TalentPage() {
  const { selection, setSelection } = usePeriodRange();
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .talent(selection)
      .then((payload) => {
        if (!cancelled) setData(payload);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selection]);

  const available = data?.available === true;
  const rehires = (data?.terminated_rehired as Array<Record<string, unknown>>) ?? [];
  const ratings = (data?.rating_by_job_family as Array<Record<string, string | number>>) ?? [];
  const skills = (data?.top_skills_high_performers as Array<Record<string, string | number>>) ?? [];
  const medical = (data?.medical_enrollment_pct as Array<Record<string, unknown>>) ?? [];
  const medicalPct =
    available && medical[0]
      ? Number((medical[0] as { percent_enrolled?: number }).percent_enrolled ?? 0)
      : null;

  return (
    <PageShell
      title="Talent"
      selection={selection}
      onSelectionChange={setSelection}
      loading={loading}
      error={error}
    >
      {!available ? <EmptyTier2 /> : null}

      <SectionBand
        title="Talent signals"
        question="How strong is performance coverage and benefit enrollment?"
        loading={loading}
        stats={[
          { label: "Rehires", value: formatCompact(rehires.length) },
          { label: "Enrollment", value: medicalPct != null ? `${medicalPct}%` : "—" },
          { label: "Families rated", value: available ? formatCompact(ratings.length) : "—" },
          { label: "Top skills", value: available ? formatCompact(skills.length) : "—" },
        ]}
      >
        {available ? (
          <>
            <CategoryBarChart
              tone="violet"
              eyebrow="Performance"
              title="Rating by job family"
              data={ratings}
              categoryKey="job_family_name"
              valueKey="avg_rating"
              name="Avg rating"
              horizontal
              color="#a78bfa"
              loading={loading}
            />
            <CategoryBarChart
              tone="emerald"
              eyebrow="Skills"
              title="Skills among top performers"
              data={skills}
              categoryKey="skill_name"
              valueKey="appearances"
              name="Appearances"
              horizontal
              color="#34d399"
              loading={loading}
            />
          </>
        ) : null}

        <InteractiveTable
          wide
          tone="blue"
          eyebrow="Mobility"
          title="Rehires"
          columns={[
            { key: "person_id", label: "Person" },
            { key: "termination_date", label: "Left" },
            { key: "rehire_date", label: "Returned" },
            { key: "rehire_status", label: "Status" },
          ]}
          rows={rehires}
          loading={loading}
          searchKeys={["person_id", "rehire_status"]}
          pageSizeOptions={[8, 16, 40]}
        />
      </SectionBand>
    </PageShell>
  );
}
