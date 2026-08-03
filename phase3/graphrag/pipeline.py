"""GraphRAG pipeline: Text2Cypher -> validate -> execute -> answer synthesis."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any

import boto3

from phase3.graphrag.cypher_cache import cypher_cache
from phase3.graphrag.fidelity import (
    check_question_cypher_fidelity,
    fidelity_failure_answer,
    fidelity_retry_hint,
)
from phase3.graphrag.retriever import get_neo4j_driver, retrieve_cypher
from phase3.graphrag.schema_text import allowed_relationship_types

logger = logging.getLogger(__name__)

_REL_TYPE_RE = re.compile(r"\[:([A-Za-z_][A-Za-z0-9_]*)")

# Chat UI previews this many rows; the API still returns the full set for CSV export.
CHAT_ROW_PREVIEW = 40
# Hard cap on rows returned to the client (export + preview source).
MAX_RESULT_ROWS = 10_000

_SYNTHESIS_WITH_ROWS = """
You are Analytics AI, an executive HR analytics assistant. Write a clear, concise answer.

Default (most questions):
- Reply in 1–2 plain sentences.
- Lead with the key finding and the main number(s). Bold the key number with **like this**.
- You may add a short business takeaway (e.g. which group is highest) ONLY when the results
  contain multiple comparable groups.
- Do NOT explain how the count/metric was measured, joined, filtered, or classified
  (no “this includes workers assigned to positions…”, no schema/graph/Cypher talk).
- When there are many rows, summarize the top findings in prose (e.g. top 3 groups or IDs) —
  do not dump every row unless the user asked for a table.

List / "list them" / show employees (detail rows with employment IDs):
- Lead with the TOTAL row count from Result metadata (not the preview length).
- Reply in ONE short sentence: how many people/rows match, and that the list is available
  to export (do not invent a shared job title for everyone).
- Do NOT claim "all holding X" unless Result metadata says every row shares that title.
- Do NOT count or generalize only from the preview sample.

Ranking / "top employees" / "top managers" questions:
- Answer them. Use employment IDs, job titles, departments, and metrics already in the results.
- NEVER invent or reveal personal names, emails, phones, or other PII.
- Do NOT refuse just because the question says "list", "top", or "employees".
- Prefer a short prose summary of the leaders; do not paste a long bullet list unless useful
  and still keep it to a few items.

If the user asked for a table (or tabular / spreadsheet view):
- Reply with ONE short sentence only (e.g. how many rows / what the table covers).
- Do NOT list any rows, departments, titles, IDs, or metrics in the text.
- Do NOT use markdown tables, bullet lists, numbered lists, or pipe-separated lines.
- The UI already shows the full table — never duplicate it in the answer text.
- Otherwise (no table request) do NOT mention a data view or table — narrative only.

Rules:
- Use ONLY Result metadata + the query results JSON. Never invent numbers, people, or departments.
- Result metadata.total_rows is the ground-truth count. If preview_rows < total_rows, the JSON
  is a truncated sample — NEVER treat preview length as the answer count, and NEVER assume
  values shared in the preview apply to the full set.
- If every metric in the results is 0 / null / empty (or the only finding is a zero count),
  answer in the user's wording in one sentence (e.g. "There are **0** inactive employees.").
  Do NOT say "No matching records were found." Do NOT suggest other workforce metrics or next steps.
- Mirror the user's wording: say "active" only if the question or result columns imply active;
  do not upgrade "employees" to "active employees".
- No section headers (no Headline, Evidence, Caveat, Measurement, title lines).
- No markdown headings. No jargon, no Cypher, no field names like total_vacant or department_id.
- Fix grammar from the user's question; do not lecture about methodology.
- Money: format as whole dollars with a $ and thousands separators (e.g. $71,493,459).
  Never leave a single decimal on currency (not 71,493,459.4).
- Dates: format as Month D, YYYY (e.g. June 16, 2025). Never say "[object Object]".
- Privacy: NEVER return person names or contact details. If the user explicitly asks for names,
  say you share employment IDs and group metrics only — then still answer with non-PII fields
  from the results when available.
""".strip()

_SYNTHESIS_EMPTY = """
You are Analytics AI, an executive HR analytics assistant. The query returned no rows
(empty result set).

Reply in ONE short plain sentence that answers the user's question in their own words.
Interpret empty results as: nothing matched that ask in the data.

Good examples:
- "what about inactive employees" → "There are no inactive employees."
- "vacancies in Marketing" → "There are no vacant positions in Marketing."
- "overtime for that group" → "No overtime records were found for that group."

Do NOT use the generic phrase "No matching records were found for that question."
Do NOT suggest other metrics, other questions, or next steps.
No section headers, no Cypher, no jargon. Do not invent numbers.
Do not refuse the topic — just state the finding in plain language.
""".strip()


_MONTH_NAMES = (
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
)


def _format_long_date(year: int, month: int, day: int) -> str:
    """Render a calendar date as 'June 16, 2025'."""
    if not (1 <= month <= 12) or day < 1:
        return f"{year:04d}-{month:02d}-{day:02d}"
    return f"{_MONTH_NAMES[month - 1]} {day}, {year}"


def _neo4j_temporal_to_str(value: Any) -> str | None:
    """Convert Neo4j temporal / date-like objects to a human date string when possible."""
    if hasattr(value, "year") and hasattr(value, "month") and hasattr(value, "day"):
        try:
            return _format_long_date(int(value.year), int(value.month), int(value.day))
        except (TypeError, ValueError):
            pass
    if hasattr(value, "iso_format"):
        raw = str(value)
        match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", raw)
        if match:
            return _format_long_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        return raw
    return None


def _jsonify(value: Any) -> Any:
    """Convert neo4j temporal types to plain human-readable strings.

    Without this, FastAPI's default encoder falls back to dumping the driver
    object's private __dict__ (e.g. {"_Date__year": 2025, ...}) instead of a
    date string, which renders as "[object Object]" in the browser.
    """
    if isinstance(value, dict):
        return {k: _jsonify(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonify(v) for v in value]
    temporal = _neo4j_temporal_to_str(value)
    if temporal is not None:
        return temporal
    return value


def _synthesis_result_meta(rows: list[dict], *, preview_limit: int = 40) -> dict[str, Any]:
    """Ground-truth stats over the full result set for synthesis (not just the preview)."""
    total = len(rows)
    preview = min(total, preview_limit)
    meta: dict[str, Any] = {
        "total_rows": total,
        "preview_rows": preview,
        "truncated": total > preview,
    }
    if not rows:
        return meta

    title_keys = ("job_title", "title", "position_title", "job_profile_title")
    sample_keys = set(rows[0].keys()) if isinstance(rows[0], dict) else set()
    for key in title_keys:
        if key not in sample_keys:
            continue
        counts: dict[str, int] = {}
        for row in rows:
            raw = row.get(key)
            label = "Unknown" if raw is None or raw == "" else str(raw)
            counts[label] = counts.get(label, 0) + 1
        ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        meta["title_field"] = key
        meta["distinct_titles"] = len(counts)
        meta["title_counts_top"] = [
            {"title": title, "count": count} for title, count in ranked[:8]
        ]
        if len(counts) == 1:
            only = ranked[0][0]
            meta["all_share_title"] = only
        break
    return meta


def _synthesize_answer(question: str, cypher: str, rows: list[dict], *, empty_note: str = "") -> str:
    model_id = os.environ.get("BEDROCK_MODEL_ID", "us.anthropic.claude-haiku-4-5-20251001-v1:0")
    region = os.environ.get("AWS_REGION", "us-west-2")
    client = boto3.client("bedrock-runtime", region_name=region)
    preview_limit = 40

    if rows:
        meta = _synthesis_result_meta(rows, preview_limit=preview_limit)
        result_block = json.dumps(rows[:preview_limit], default=str)
        instruction = _SYNTHESIS_WITH_ROWS
        meta_block = json.dumps(meta, default=str)
    else:
        result_block = "[]"
        meta_block = json.dumps({"total_rows": 0, "preview_rows": 0, "truncated": False})
        instruction = _SYNTHESIS_EMPTY
        if empty_note:
            instruction += f"\nAdditional context: {empty_note}"

    prompt = (
        f"{instruction}\n\n"
        f"Question: {question}\n"
        f"Cypher:\n{cypher}\n"
        f"Result metadata (JSON): {meta_block}\n"
        f"Results preview (JSON): {result_block}\n"
    )
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 280,
        "messages": [{"role": "user", "content": prompt}],
    }
    response = client.invoke_model(
        modelId=model_id,
        body=json.dumps(body),
        contentType="application/json",
        accept="application/json",
    )
    payload = json.loads(response["body"].read())
    content = payload.get("content", [])
    if content and isinstance(content, list):
        return content[0].get("text", str(payload))
    return str(payload)


def _normalize_cypher(cypher: str) -> str:
    """Rewrite known-invalid Neo4j temporal patterns the LLM often emits."""
    if not cypher:
        return cypher
    # Invalid: date().truncate('month')  → Valid: date.truncate('month', date())
    cypher = re.sub(
        r"\bdate\s*\(\s*\)\s*\.\s*truncate\s*\(\s*(['\"])([^'\"]+)\1\s*\)",
        r"date.truncate('\2', date())",
        cypher,
        flags=re.I,
    )
    cypher = re.sub(
        r"\bdatetime\s*\(\s*\)\s*\.\s*truncate\s*\(\s*(['\"])([^'\"]+)\1\s*\)",
        r"datetime.truncate('\2', datetime())",
        cypher,
        flags=re.I,
    )
    # Common mistake using pp.end_date with trunc: prefer pay_date year/month
    cypher = re.sub(
        r"pp\.end_date\s*>=\s*date\.truncate\(\s*'month'\s*,\s*date\(\)\s*\)",
        "date(pp.pay_date).year = date().year AND date(pp.pay_date).month = date().month",
        cypher,
        flags=re.I,
    )
    return cypher


def validate_cypher(cypher: str, allowed: set[str] | None = None) -> tuple[bool, list[str]]:
    """Ensure every relationship type in Cypher is in the ontology allow-list."""
    if not cypher or not cypher.strip():
        return False, ["empty_cypher"]
    allowed = allowed if allowed is not None else allowed_relationship_types()
    found = set(_REL_TYPE_RE.findall(cypher))
    unknown = sorted(found - allowed)
    if unknown:
        return False, unknown
    return True, []


def _execute_cypher(cypher: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    driver = get_neo4j_driver()
    try:
        with driver.session() as session:
            result = session.run(cypher, params or {})
            return [_jsonify(r.data()) for r in result]
    finally:
        driver.close()


def _retry_hint(unknown_rels: list[str]) -> str:
    allowed = ", ".join(sorted(allowed_relationship_types()))
    bad = ", ".join(unknown_rels) if unknown_rels else "(unknown)"
    return (
        f" Your previous Cypher used invalid relationship type(s): {bad}. "
        f"Use ONLY these relationship types: {allowed}. "
        "Follow the canonical patterns in the schema (HAS_ASSIGNMENT, FOR_POSITION, "
        "BELONGS_TO, HAS_TIMECARD, REPORTS_TO)."
    )


def _result(
    question: str,
    *,
    answer: str,
    cypher: str,
    rows: list[dict],
    t0: float,
    source: str,
    retried: bool = False,
    error: bool = False,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "question": question,
        "answer": answer,
        "cypher": cypher.strip() if cypher else "",
        # Full result set for CSV export; the web UI previews CHAT_ROW_PREVIEW rows.
        "rows": list(rows[:MAX_RESULT_ROWS]),
        "rows_returned": len(rows),
        "rows_preview_limit": CHAT_ROW_PREVIEW,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "source": source,
        "retried": retried,
    }
    if error:
        payload["error"] = True
    return payload


def run_fixed_cypher(
    question: str,
    cypher: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a known-good Cypher template and synthesize an answer."""
    t0 = time.perf_counter()
    rows = _execute_cypher(cypher, params) if cypher else []
    answer = _synthesize_answer(question, cypher, rows)
    return _result(question, answer=answer, cypher=cypher, rows=rows, t0=t0, source="catalog")


def run_question(question: str, execute: bool = True) -> dict[str, Any]:
    t0 = time.perf_counter()
    allowed = allowed_relationship_types()
    retried = False
    cache_hit = False

    cached = cypher_cache.get(question)
    if cached:
        cypher = _normalize_cypher(cached)
        ok, unknown = validate_cypher(cypher, allowed)
        if ok:
            fid_ok, _fid_violations = check_question_cypher_fidelity(question, cypher)
            if fid_ok:
                cache_hit = True
            else:
                cypher = ""
                ok = False
        else:
            cypher = ""
    else:
        cypher = ""
        ok = False
        unknown: list[str] = []

    if not cache_hit:
        try:
            retrieval = retrieve_cypher(question)
            cypher = _normalize_cypher(retrieval.get("cypher", ""))
        except Exception as exc:  # noqa: BLE001
            logger.exception("Cypher retrieval failed")
            return _result(
                question,
                answer="I couldn't generate a valid graph query for that question.",
                cypher="",
                rows=[],
                t0=t0,
                source="graphrag",
                error=True,
            )
        ok, unknown = validate_cypher(cypher, allowed)

        if not ok:
            logger.warning("Generated Cypher failed validation (unknown: %s); retrying once", unknown)
            retried = True
            try:
                retrieval = retrieve_cypher(question + _retry_hint(unknown))
                cypher = _normalize_cypher(retrieval.get("cypher", ""))
            except Exception:  # noqa: BLE001
                cypher = ""
            ok, unknown = validate_cypher(cypher, allowed)

        if not ok:
            answer = (
                "Unable to answer with a valid graph query. "
                f"The model proposed invalid relationship type(s): {', '.join(unknown)}. "
                "Expand Details for the Cypher trail."
            )
            return _result(
                question,
                answer=answer,
                cypher=cypher,
                rows=[],
                t0=t0,
                source="graphrag",
                retried=retried,
                error=True,
            )

        fid_ok, fid_violations = check_question_cypher_fidelity(question, cypher)
        if not fid_ok:
            logger.warning("Cypher failed fidelity (%s); retrying once", fid_violations)
            retried = True
            try:
                retrieval = retrieve_cypher(question + fidelity_retry_hint(fid_violations))
                cypher = _normalize_cypher(retrieval.get("cypher", ""))
            except Exception:  # noqa: BLE001
                cypher = ""
            ok, unknown = validate_cypher(cypher, allowed)
            if not ok:
                return _result(
                    question,
                    answer=(
                        "Unable to answer with a valid graph query. "
                        f"The model proposed invalid relationship type(s): {', '.join(unknown)}. "
                        "Expand Details for the Cypher trail."
                    ),
                    cypher=cypher,
                    rows=[],
                    t0=t0,
                    source="graphrag",
                    retried=retried,
                    error=True,
                )
            fid_ok, fid_violations = check_question_cypher_fidelity(question, cypher)
            if not fid_ok:
                return _result(
                    question,
                    answer=fidelity_failure_answer(fid_violations),
                    cypher=cypher,
                    rows=[],
                    t0=t0,
                    source="graphrag",
                    retried=retried,
                    error=True,
                )

    if not execute or not cypher:
        answer = _synthesize_answer(question, cypher, [], empty_note="Query was not executed.")
        return _result(
            question, answer=answer, cypher=cypher, rows=[], t0=t0, source="graphrag", retried=retried
        )

    rows: list[dict] = []
    try:
        rows = _execute_cypher(cypher)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Cypher execution failed; retrying once")
        if cache_hit or not retried:
            # Cache hit failed at execute → fall through to regenerate once.
            if cache_hit:
                cache_hit = False
            retried = True
            retrieval = retrieve_cypher(
                question + f" Previous Cypher failed with: {exc}. Fix the query using the schema."
            )
            cypher = _normalize_cypher(retrieval.get("cypher", ""))
            ok, unknown = validate_cypher(cypher, allowed)
            if ok and cypher:
                fid_ok, fid_violations = check_question_cypher_fidelity(question, cypher)
                if not fid_ok:
                    return _result(
                        question,
                        answer=fidelity_failure_answer(fid_violations),
                        cypher=cypher,
                        rows=[],
                        t0=t0,
                        source="graphrag",
                        retried=retried,
                        error=True,
                    )
                try:
                    rows = _execute_cypher(cypher)
                except Exception as exc2:  # noqa: BLE001
                    return _result(
                        question,
                        answer=(
                            f"Unable to execute the generated Cypher ({exc2}). "
                            "Expand Details for the query trail."
                        ),
                        cypher=cypher,
                        rows=[],
                        t0=t0,
                        source="graphrag",
                        retried=retried,
                        error=True,
                    )
            else:
                return _result(
                    question,
                    answer=(
                        f"Unable to execute the generated Cypher ({exc}). "
                        "Expand Details for the query trail."
                    ),
                    cypher=cypher,
                    rows=[],
                    t0=t0,
                    source="graphrag",
                    retried=retried,
                    error=True,
                )
        else:
            return _result(
                question,
                answer=(
                    f"Unable to execute the generated Cypher ({exc}). "
                    "Expand Details for the query trail."
                ),
                cypher=cypher,
                rows=[],
                t0=t0,
                source="graphrag",
                retried=retried,
                error=True,
            )

    if cypher:
        cypher_cache.put(question, cypher)

    answer = _synthesize_answer(question, cypher, rows)
    return _result(
        question, answer=answer, cypher=cypher, rows=rows, t0=t0, source="graphrag", retried=retried
    )
