import { useMemo, useState } from "react";
import {
  ChartFilterSelect,
  ChartSearch,
  ChartToolbar,
  SegmentControl,
} from "./ChartControls";
import { RankedTable } from "./RankedTable";
import { SignalPanel, type SignalTone } from "./SignalPanel";

type Column = { key: string; label: string };

type Props = {
  title: string;
  columns: Column[];
  rows: Array<Record<string, unknown>>;
  loading?: boolean;
  wide?: boolean;
  takeaway?: string;
  searchKeys?: string[];
  groupKey?: string;
  groupLabel?: string;
  pageSizeOptions?: number[];
  tone?: SignalTone;
  eyebrow?: string;
};

export function InteractiveTable({
  title,
  columns,
  rows,
  loading,
  wide,
  takeaway,
  searchKeys,
  groupKey,
  groupLabel = "Group",
  pageSizeOptions = [8, 16, 40],
  tone = "blue",
  eyebrow = "Detail",
}: Props) {
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState("all");
  const [pageSize, setPageSize] = useState(String(pageSizeOptions[0] ?? 8));
  const [sortKey, setSortKey] = useState(columns[0]?.key ?? "");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  const groupOptions = useMemo(() => {
    if (!groupKey) return [];
    const values = Array.from(
      new Set(rows.map((r) => String(r[groupKey] ?? "")).filter(Boolean)),
    ).sort((a, b) => a.localeCompare(b));
    return [
      { value: "all", label: `All ${groupLabel.toLowerCase()}s` },
      ...values.map((v) => ({ value: v, label: v })),
    ];
  }, [rows, groupKey, groupLabel]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    let next = [...rows];
    if (groupKey && group !== "all") {
      next = next.filter((r) => String(r[groupKey] ?? "") === group);
    }
    if (q) {
      const keys = searchKeys?.length ? searchKeys : columns.map((c) => c.key);
      next = next.filter((r) =>
        keys.some((k) => String(r[k] ?? "").toLowerCase().includes(q)),
      );
    }
    next.sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      if (typeof av === "number" && typeof bv === "number") {
        return sortDir === "asc" ? av - bv : bv - av;
      }
      const as = String(av ?? "");
      const bs = String(bv ?? "");
      return sortDir === "asc" ? as.localeCompare(bs) : bs.localeCompare(as);
    });
    return next;
  }, [rows, groupKey, group, query, searchKeys, columns, sortKey, sortDir]);

  const limit = pageSize === "all" ? filtered.length : Number(pageSize);
  const visible = filtered.slice(0, limit);

  return (
    <SignalPanel
      wide={wide}
      tone={tone}
      eyebrow={eyebrow}
      title={title}
      takeaway={takeaway}
      loading={loading}
      empty={!loading && filtered.length === 0}
      emptyMessage="No rows for this filter."
      filters={
        <ChartToolbar
          more={
            <>
              <ChartFilterSelect
                label="Sort by"
                value={sortKey}
                options={columns.map((c) => ({ value: c.key, label: c.label }))}
                onChange={setSortKey}
              />
              <SegmentControl
                label="A–Z"
                value={sortDir}
                options={[
                  { value: "asc", label: "A→Z" },
                  { value: "desc", label: "Z→A" },
                ]}
                onChange={(v) => setSortDir(v as "asc" | "desc")}
              />
              <ChartFilterSelect
                label="Rows shown"
                value={pageSize}
                options={[
                  ...pageSizeOptions.map((n) => ({ value: String(n), label: `Show ${n}` })),
                  { value: "all", label: "Show all" },
                ]}
                onChange={setPageSize}
              />
            </>
          }
        >
          {groupKey ? (
            <ChartFilterSelect
              label={groupLabel}
              value={group}
              options={groupOptions}
              onChange={setGroup}
            />
          ) : null}
          <ChartSearch value={query} onChange={setQuery} placeholder="Type to find…" />
        </ChartToolbar>
      }
    >
      <div className="chart-table-scroll signal-table">
        <p className="table-count muted">
          Showing {visible.length} of {filtered.length}
          {filtered.length !== rows.length ? ` (from ${rows.length} total)` : ""}
        </p>
        <RankedTable columns={columns} rows={visible} />
      </div>
    </SignalPanel>
  );
}
