const MONTHS_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MONTHS_LONG = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

/** Convert "2026-01" → "Jan 2026" */
export function formatPeriodLabel(period: string | undefined | null): string {
  if (!period) return "—";
  const [y, m] = period.split("-").map(Number);
  if (!y || !m) return period;
  return `${MONTHS_SHORT[m - 1]} ${y}`;
}

/** Convert ISO / Neo4j date strings to "June 16, 2025". */
export function formatLongDate(value: string | null | undefined): string | null {
  if (!value) return null;
  const match = String(value).match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (!year || month < 1 || month > 12 || day < 1) return null;
  return `${MONTHS_LONG[month - 1]} ${day}, ${year}`;
}

export function formatCompact(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const abs = Math.abs(value);
  if (abs >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
  if (abs >= 10_000) return `${(value / 1_000).toFixed(1)}K`;
  return value.toLocaleString(undefined, { maximumFractionDigits: 0 });
}

export function formatCurrency(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const abs = Math.abs(value);
  if (abs >= 1_000_000) return `$${(value / 1_000_000).toFixed(2)}M`;
  if (abs >= 1_000) return `$${Math.round(value / 1000).toLocaleString()}K`;
  return `$${value.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
}

/** Whole-dollar money for Ask AI tables and spoken-style displays. */
export function formatMoney(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const rounded = Math.round(value);
  return `$${rounded.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
}

export function formatHours(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${formatCompact(value)} hrs`;
}

const MONEY_KEY = /(pay|salary|compensation|amount|gross|net|wage|cost)/i;
const DATE_KEY = /(date|hire|terminat|effective|start|end|pay_date)/i;

export function isMoneyColumn(key: string): boolean {
  return MONEY_KEY.test(key);
}

export function isDateColumn(key: string): boolean {
  return DATE_KEY.test(key);
}

export function truncateLabel(label: string, max = 22): string {
  if (label.length <= max) return label;
  return `${label.slice(0, max - 1)}…`;
}

export function withDisplayPeriod<T extends { period: string }>(rows: T[]): Array<T & { label: string }> {
  return rows.map((row) => ({ ...row, label: formatPeriodLabel(row.period) }));
}
