import { useEffect, useMemo, useRef, useState } from "react";
import type { AskResponse } from "../types/metrics";
import { api } from "../api/client";
import { AskAnswer } from "./AskAnswer";
import { wantsDataView, shouldOfferExport, shouldShowResultsPanel, CHAT_ROW_PREVIEW } from "../utils/askIntent";
import { downloadCsv } from "../utils/downloadCsv";
import {
  formatLongDate,
  formatMoney,
  isDateColumn,
  isMoneyColumn,
} from "../utils/format";

const STARTER_QUESTIONS = [
  "How many active employees are in the Engineering job family?",
  "What is the headcount by department?",
  "Which departments have the highest overtime hours?",
  "What is the average base salary by grade?",
  "Which organizations grew the fastest this year?",
] as const;

const COMPOSER_PLACEHOLDER = "Ask about headcount, compensation, overtime, or org structure";

const LABEL_MAP: Record<string, string> = {
  manager_employment_id: "Manager ID",
  employment_id: "Employee ID",
  job_title: "Title",
  job_code: "Job code",
  manager_status: "Status",
  direct_report_count: "Direct reports",
  department_name: "Department",
  vacant_count: "Vacancies",
  vacant_position_count: "Vacancies",
  total_overtime_hours: "OT hours",
  grade_name: "Grade",
  avg_base_salary: "Avg base pay",
  employee_count: "People",
  pay_period_id: "Pay period",
  paygroup_id: "Pay group",
  employees_with_payroll: "People paid",
  employees_paid: "People paid",
  legal_entity_name: "Legal entity",
  division_name: "Division",
  job_family_name: "Job family",
};

function humanLabel(key: string): string {
  return LABEL_MAP[key] || key.replace(/_/g, " ");
}

function formatCell(key: string, value: unknown): string {
  if (value == null) return "—";
  if (typeof value === "number") {
    if (isMoneyColumn(key)) return formatMoney(value);
    return Number.isInteger(value)
      ? value.toLocaleString()
      : value.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }
  if (typeof value === "string") {
    if (isDateColumn(key) || /^\d{4}-\d{2}-\d{2}/.test(value)) {
      return formatLongDate(value) ?? value;
    }
    return value;
  }
  return String(value);
}

function ResultsList({ rows }: { rows: Array<Record<string, unknown>> }) {
  const columns = useMemo(() => {
    if (!rows.length) return [] as string[];
    const preferred = [
      "manager_employment_id",
      "employment_id",
      "job_title",
      "job_code",
      "direct_report_count",
      "department_name",
      "vacant_count",
      "vacant_position_count",
      "total_overtime_hours",
      "grade_name",
      "avg_base_salary",
      "employee_count",
      "pay_period_id",
      "paygroup_id",
      "employees_with_payroll",
      "employees_paid",
      "legal_entity_name",
      "division_name",
      "job_family_name",
      "manager_status",
    ];
    const keys = Object.keys(rows[0]);
    const ordered = preferred.filter((k) => keys.includes(k));
    const rest = keys.filter((k) => !ordered.includes(k));
    return [...ordered, ...rest].slice(0, 5);
  }, [rows]);

  if (!rows.length || !columns.length) return null;

  return (
    <div className="ask-results">
      <table className="ask-results-table">
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col}>{humanLabel(col)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, 25).map((row, idx) => (
            <tr key={idx}>
              {columns.map((col) => (
                <td key={col}>{formatCell(col, row[col])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > 25 ? (
        <p className="ask-meta muted">Showing 25 of {rows.length} rows.</p>
      ) : null}
    </div>
  );
}

type ChatMessage =
  | { id: string; kind: "user"; text: string }
  | { id: string; kind: "pending" }
  | { id: string; kind: "answer"; response: AskResponse }
  | { id: string; kind: "error"; text: string };

function nextId(): string {
  return `m-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function AssistantAnswerBubble({ response }: { response: AskResponse }) {
  const allRows = response.rows?.length ? response.rows : [];
  const previewLimit =
    typeof response.rows_preview_limit === "number" && response.rows_preview_limit > 0
      ? response.rows_preview_limit
      : CHAT_ROW_PREVIEW;
  const displayRows = allRows.slice(0, previewLimit);
  const totalRows =
    typeof response.rows_returned === "number" ? response.rows_returned : allRows.length;
  const truncated = totalRows > displayRows.length;
  const explicitTable = !response.refused && wantsDataView(response.question);
  const showResultsPanel =
    !response.refused &&
    shouldShowResultsPanel({
      question: response.question,
      rowCount: allRows.length,
    });
  const showExport =
    !response.refused &&
    shouldOfferExport({
      question: response.question,
      rowCount: Math.max(displayRows.length, allRows.length),
      rowsReturned: totalRows,
    });
  const exportRows = allRows.length ? allRows : displayRows;

  return (
    <>
      {explicitTable ? null : <AskAnswer text={response.answer} />}
      {showExport && !showResultsPanel ? (
        <div className="ask-export-bar">
          <p className="ask-meta muted" style={{ margin: 0 }}>
            {truncated
              ? `Showing ${displayRows.length} of ${totalRows} in chat — Export CSV downloads all ${exportRows.length} rows.`
              : `Export ${exportRows.length} result row${exportRows.length === 1 ? "" : "s"} as CSV.`}
          </p>
          <button
            type="button"
            className="ask-export-btn"
            onClick={() => downloadCsv("analytics-ai-export.csv", exportRows)}
          >
            Export CSV
          </button>
        </div>
      ) : null}
      {showResultsPanel ? (
        <details className="ask-details" open>
          <summary className="ask-details-summary">
            <span>
              Results ({displayRows.length} {displayRows.length === 1 ? "row" : "rows"}
              {truncated ? ` of ${totalRows}` : ""} — scroll or export for the full set)
            </span>
            {showExport ? (
              <button
                type="button"
                className="ask-export-btn"
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  downloadCsv("analytics-ai-export.csv", exportRows);
                }}
              >
                Export CSV
              </button>
            ) : null}
          </summary>
          <div className="ask-results-scroll">
            <ResultsList rows={displayRows} />
          </div>
        </details>
      ) : null}
      {!response.refused ? (
        <details className="ask-details">
          <summary>
            Cypher
            {typeof response.latency_ms === "number"
              ? ` · ${response.latency_ms.toLocaleString()} ms`
              : ""}
          </summary>
          {response.cypher ? (
            <pre className="cypher">{response.cypher}</pre>
          ) : (
            <p className="muted">No Cypher was generated for this answer.</p>
          )}
        </details>
      ) : null}
    </>
  );
}

function ChatBubble({ message }: { message: ChatMessage }) {
  if (message.kind === "user") {
    return (
      <div className="ask-msg ask-msg-user">
        <div className="ask-avatar ask-avatar-user" aria-hidden>
          You
        </div>
        <div className="ask-bubble ask-bubble-user">{message.text}</div>
      </div>
    );
  }

  const bubbleClass = [
    "ask-bubble",
    "ask-bubble-assistant",
    message.kind === "error" ? "ask-bubble-error" : "",
    message.kind === "answer" && message.response.refused ? "ask-bubble-refused" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className="ask-msg ask-msg-assistant">
      <div className="ask-avatar ask-avatar-ai" aria-hidden>
        AI
      </div>
      <div className={bubbleClass}>
        {message.kind === "pending" ? (
          <div className="ask-typing" aria-label="Thinking">
            <span />
            <span />
            <span />
          </div>
        ) : message.kind === "error" ? (
          <p className="ask-answer-p" style={{ margin: 0 }}>
            {message.text}
          </p>
        ) : (
          <AssistantAnswerBubble response={message.response} />
        )}
      </div>
    </div>
  );
}

export function AskPanel() {
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const threadRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const el = threadRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [messages]);

  async function submit(q: string) {
    const text = q.trim();
    if (!text || sending) return;
    const pendingId = nextId();
    const history = messages
      .filter((m): m is Extract<ChatMessage, { kind: "user" } | { kind: "answer" }> =>
        m.kind === "user" || m.kind === "answer",
      )
      .slice(-4)
      .map((m) =>
        m.kind === "user"
          ? { role: "user" as const, content: m.text }
          : { role: "assistant" as const, content: m.response.answer },
      );
    setMessages((prev) => [...prev, { id: nextId(), kind: "user", text }, { id: pendingId, kind: "pending" }]);
    setInput("");
    setSending(true);
    try {
      const response = await api.ask(text, history);
      setMessages((prev) =>
        prev.map((m) => (m.id === pendingId ? { id: pendingId, kind: "answer", response } : m)),
      );
    } catch (err) {
      const errText =
        err instanceof Error
          ? err.message
          : "Something went wrong reaching Ask AI. Check that the API is running, then try again.";
      setMessages((prev) =>
        prev.map((m) => (m.id === pendingId ? { id: pendingId, kind: "error", text: errText } : m)),
      );
    } finally {
      setSending(false);
    }
  }

  const hasMessages = messages.length > 0;

  return (
    <div className="ask-console">
      <div className="ask-workspace">
        <div className="ask-chat">
          <div className="ask-thread" ref={threadRef}>
            {hasMessages ? (
              messages.map((m) => <ChatBubble key={m.id} message={m} />)
            ) : (
              <div className="ask-chat-intro">
                <div className="ask-intro-spacer" aria-hidden />
                <div className="ask-starters" role="list" aria-label="Starter questions">
                  {STARTER_QUESTIONS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      className="ask-starter-chip"
                      role="listitem"
                      disabled={sending}
                      onClick={() => void submit(q)}
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          <form
            className="ask-composer"
            onSubmit={(e) => {
              e.preventDefault();
              void submit(input);
            }}
          >
            <input
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={COMPOSER_PLACEHOLDER}
              aria-label="Ask Analytics AI"
              disabled={sending}
            />
            <button type="submit" disabled={sending || !input.trim()}>
              {sending ? "Sending…" : "Send"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
