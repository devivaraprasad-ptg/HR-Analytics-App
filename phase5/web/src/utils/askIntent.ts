/** Detect when the user wants a table view or a downloadable export. */

/** Rows shown in chat; full `response.rows` is used for CSV export. */
export const CHAT_ROW_PREVIEW = 40;

/** Show a scrollable results panel + Export when there are this many rows or more. */
export const MULTI_ROW_EXPORT_THRESHOLD = 5;

const TABLE_VIEW_RE =
  /\b(table|tables|in\s+a\s+table|as\s+a\s+table|show\s+(me\s+)?(a\s+)?table|tabular|spreadsheet)\b/i;

const EXPORT_OR_LIST_RE =
  /\b(list(\s+down)?|list\s+out|export|download|csv|full\s+list|show\s+all|dump)\b/i;

export function wantsDataView(question: string | null | undefined): boolean {
  const q = (question || "").trim();
  if (!q) return false;
  return TABLE_VIEW_RE.test(q);
}

/** Explicit list / export / download wording. */
export function wantsExport(question: string | null | undefined): boolean {
  const q = (question || "").trim();
  if (!q) return false;
  return EXPORT_OR_LIST_RE.test(q) || TABLE_VIEW_RE.test(q);
}

/**
 * Show Export CSV when the user asked to list/export/table, chat is truncating,
 * or there are enough rows that a prose summary cannot show everything.
 */
export function shouldOfferExport(options: {
  question?: string | null;
  rowCount: number;
  rowsReturned?: number | null;
}): boolean {
  const { question, rowCount, rowsReturned } = options;
  if (rowCount <= 0) return false;
  if (wantsExport(question)) return true;
  if (typeof rowsReturned === "number" && rowsReturned > rowCount) return true;
  if (rowCount >= MULTI_ROW_EXPORT_THRESHOLD) return true;
  return false;
}

/** Show a scrollable results table for multi-row breakdowns (not only explicit "table" asks). */
export function shouldShowResultsPanel(options: {
  question?: string | null;
  rowCount: number;
}): boolean {
  const { question, rowCount } = options;
  if (rowCount <= 0) return false;
  if (wantsDataView(question)) return true;
  return rowCount >= MULTI_ROW_EXPORT_THRESHOLD;
}
