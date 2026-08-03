import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { PageShell } from "../components/PageShell";
import { PayPeriodNote } from "../components/PayPeriodNote";
import { AreaSeriesChart, CategoryBarChart } from "../components/SimpleCharts";
import { SectionBand } from "../components/SectionBand";
import { usePeriodRange } from "../hooks/usePeriodRange";
import { formatCompact, formatCurrency } from "../utils/format";

type MonthRow = {
  period?: string;
  year: number;
  month: number;
  employees_paid?: number;
  total_gross_pay?: number;
  total_net_pay?: number;
};

export function PayrollPage() {
  const { selection, setSelection } = usePeriodRange();
  const [paidPaygroup, setPaidPaygroup] = useState("all");
  const [grossPaygroup, setGrossPaygroup] = useState("all");
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    setData(null);
    api
      .payroll(selection, controller.signal)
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

  const paygroups = (data?.filters as { paygroups?: string[] } | undefined)?.paygroups ?? [];
  const paygroupOptions = useMemo(
    () => [{ value: "all", label: "All pay groups" }, ...paygroups.map((id) => ({ value: id, label: id }))],
    [paygroups],
  );

  const monthlyFor = (paygroup: string) => {
    const byPg = data?.payroll_monthly_by_paygroup as Record<string, MonthRow[]> | undefined;
    const rows =
      paygroup === "all"
        ? ((data?.payroll_monthly as MonthRow[] | undefined) ?? [])
        : (byPg?.[paygroup] ?? []);
    return rows.map((row) => ({
      period: row.period ?? `${row.year}-${String(row.month).padStart(2, "0")}`,
      employees_paid: Number(row.employees_paid ?? 0),
      total_gross_pay: Number(row.total_gross_pay ?? 0),
      total_net_pay: Number(row.total_net_pay ?? 0),
    }));
  };

  const paidMonthly = useMemo(() => monthlyFor(paidPaygroup), [data, paidPaygroup]);
  const grossMonthly = useMemo(() => monthlyFor(grossPaygroup), [data, grossPaygroup]);

  const byGroup = (data?.payroll_by_paygroup as Array<Record<string, string | number>>) ?? [];

  const totalGross = grossMonthly.reduce((s, r) => s + r.total_gross_pay, 0);
  const totalNet = grossMonthly.reduce((s, r) => s + r.total_net_pay, 0);
  const latestPaid = paidMonthly.length ? paidMonthly[paidMonthly.length - 1].employees_paid : null;
  const riskFlags = Number(data?.negative_net_pay ?? 0);

  return (
    <PageShell
      title="Payroll"
      selection={selection}
      onSelectionChange={setSelection}
      loading={loading}
      error={error}
      note={<PayPeriodNote note={data?.payroll_note as string | undefined} />}
    >
      <SectionBand
        title="Cost & coverage"
        question="Is payroll coverage and spend moving as expected?"
        loading={loading}
        stats={[
          { label: "People paid", value: formatCompact(latestPaid) },
          { label: "Gross", value: formatCurrency(totalGross) },
          { label: "Net", value: formatCurrency(totalNet) },
          { label: "Risk flags", value: formatCompact(riskFlags) },
        ]}
      >
        <AreaSeriesChart
          wide
          tone="emerald"
          eyebrow="Coverage"
          title="Coverage trend"
          data={paidMonthly}
          dataKey="employees_paid"
          name="People paid"
          color="#34d399"
          loading={loading}
          controls={[
            {
              kind: "select",
              label: "Pay group",
              value: paidPaygroup,
              options: paygroupOptions,
              onChange: setPaidPaygroup,
            },
          ]}
        />
        <AreaSeriesChart
          tone="blue"
          eyebrow="Spend"
          title="Spend trend"
          data={grossMonthly}
          dataKey="total_gross_pay"
          name="Gross pay"
          money
          color="#60a5fa"
          loading={loading}
          controls={[
            {
              kind: "select",
              label: "Pay group",
              value: grossPaygroup,
              options: paygroupOptions,
              onChange: setGrossPaygroup,
            },
          ]}
          metrics={[
            { value: "total_gross_pay", label: "Gross", money: true },
            { value: "total_net_pay", label: "Net", money: true },
          ]}
        />
        <CategoryBarChart
          wide
          tone="violet"
          eyebrow="Groups"
          title="Spend by pay group"
          data={byGroup}
          categoryKey="paygroup_id"
          valueKey="total_gross_pay"
          name="Gross"
          money
          color="#a78bfa"
          loading={loading}
          valueKeys={[
            { value: "total_gross_pay", label: "Gross", money: true },
            { value: "total_net_pay", label: "Net", money: true },
          ]}
        />
      </SectionBand>
    </PageShell>
  );
}
