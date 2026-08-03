import type {
  AskResponse,
  AvailablePeriodsResponse,
  CatalogResponse,
  HealthResponse,
  InsightsResponse,
  OverviewResponse,
  PeriodDriversResponse,
  PeriodSelection,
  ReviewSearchResponse,
} from "../types/metrics";

async function parseJsonResponse<T>(res: Response, path: string): Promise<T> {
  const contentType = res.headers.get("content-type") || "";
  const text = await res.text();
  const looksHtml =
    contentType.includes("text/html") ||
    /^\s*<!doctype/i.test(text) ||
    /^\s*<html/i.test(text);

  if (looksHtml) {
    throw new Error(
      `API returned HTML instead of JSON for ${path}. ` +
        "Start the FastAPI backend on port 8001 (`python -m phase5.start_api`) " +
        "and open the UI via Vite at http://localhost:5173 (not a static dist file).",
    );
  }

  if (!res.ok) {
    let message = text || res.statusText || `Request failed (${res.status})`;
    if (
      !text.trim() ||
      /^Internal Server Error$/i.test(text.trim()) ||
      res.status === 502 ||
      res.status === 503
    ) {
      message =
        "Ask AI is temporarily unavailable (API may be restarting). " +
        "Wait a few seconds and try again.";
    } else {
      try {
        const parsed = JSON.parse(text) as { detail?: unknown };
        if (typeof parsed.detail === "string") {
          if (/Neo\.ClientError|SyntaxError|neo4j/i.test(parsed.detail)) {
            message =
              "Payroll data could not be loaded right now because of a database query issue. " +
              "Please retry in a moment, or try a different period range.";
          } else {
            message = parsed.detail;
          }
        }
      } catch {
        /* keep raw message */
      }
    }
    throw new Error(message);
  }

  try {
    return JSON.parse(text) as T;
  } catch {
    throw new Error(
      `Invalid JSON from ${path}. Is the Phase 5 API running on http://127.0.0.1:8001?`,
    );
  }
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(path, { signal });
  return parseJsonResponse<T>(res, path);
}

async function postJson<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  return parseJsonResponse<T>(res, path);
}

export function periodQuery(selection: PeriodSelection): string {
  if (selection.mode === "custom") {
    return `range=6m&start=${encodeURIComponent(selection.start)}&end=${encodeURIComponent(selection.end)}`;
  }
  return `range=${encodeURIComponent(selection.range)}`;
}

export const api = {
  health: (signal?: AbortSignal) => getJson<HealthResponse>("/api/health", signal),
  catalog: (signal?: AbortSignal) => getJson<CatalogResponse>("/api/catalog", signal),
  overview: (spanThreshold = 5, signal?: AbortSignal) =>
    getJson<OverviewResponse>(
      `/api/metrics/overview?span_threshold=${encodeURIComponent(String(spanThreshold))}`,
      signal,
    ),
  periodDrivers: (
    year: number,
    month: number,
    paygroup?: string,
    signal?: AbortSignal,
  ) => {
    const params = new URLSearchParams({
      year: String(year),
      month: String(month),
    });
    if (paygroup && paygroup !== "all") params.set("paygroup", paygroup);
    return getJson<PeriodDriversResponse>(
      `/api/metrics/period-drivers?${params.toString()}`,
      signal,
    );
  },
  periods: (signal?: AbortSignal) =>
    getJson<AvailablePeriodsResponse>("/api/metrics/periods", signal),
  insights: (selection: PeriodSelection, signal?: AbortSignal) =>
    getJson<InsightsResponse>(`/api/metrics/insights?${periodQuery(selection)}`, signal),
  workforce: (selection: PeriodSelection, signal?: AbortSignal) =>
    getJson<Record<string, unknown>>(`/api/metrics/workforce?${periodQuery(selection)}`, signal),
  organization: (selection: PeriodSelection, spanThreshold = 5, signal?: AbortSignal) =>
    getJson<Record<string, unknown>>(
      `/api/metrics/organization?${periodQuery(selection)}&span_threshold=${encodeURIComponent(String(spanThreshold))}`,
      signal,
    ),
  compensation: (
    selection: PeriodSelection,
    filters?: {
      job_family_id?: string;
      department_id?: string;
      min_employees?: number;
    },
    signal?: AbortSignal,
  ) => {
    const parts = [periodQuery(selection)];
    if (filters?.job_family_id && filters.job_family_id !== "all") {
      parts.push(`job_family_id=${encodeURIComponent(filters.job_family_id)}`);
    }
    if (filters?.department_id && filters.department_id !== "all") {
      parts.push(`department_id=${encodeURIComponent(filters.department_id)}`);
    }
    if (filters?.min_employees != null) {
      parts.push(`min_employees=${encodeURIComponent(String(filters.min_employees))}`);
    }
    return getJson<Record<string, unknown>>(
      `/api/metrics/compensation?${parts.join("&")}`,
      signal,
    );
  },
  payroll: (selection: PeriodSelection, signal?: AbortSignal) =>
    getJson<Record<string, unknown>>(`/api/metrics/payroll?${periodQuery(selection)}`, signal),
  time: (selection: PeriodSelection, signal?: AbortSignal) =>
    getJson<Record<string, unknown>>(`/api/metrics/time?${periodQuery(selection)}`, signal),
  talent: (selection: PeriodSelection, signal?: AbortSignal) =>
    getJson<Record<string, unknown>>(`/api/metrics/talent?${periodQuery(selection)}`, signal),
  ask: (
    question: string,
    history?: Array<{ role: "user" | "assistant"; content: string }>,
    signal?: AbortSignal,
  ) => postJson<AskResponse>("/api/ask", { question, history: history ?? [] }, signal),
  reviewStatus: (signal?: AbortSignal) =>
    getJson<{ available: boolean }>("/api/reviews/status", signal),
  searchReviews: (query: string, top_k = 5, signal?: AbortSignal) =>
    postJson<ReviewSearchResponse>("/api/reviews/search", { query, top_k }, signal),
};
