"""Ask AI service: guardrails, then GraphRAG (Bedrock Text2Cypher → Neo4j → answer)."""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from phase5.api.ask.conversation import resolve_follow_up
from phase5.api.ask.guardrails import evaluate_question, is_greeting, normalize_phrasing
from phase5.api.metrics.service import load_catalog

logger = logging.getLogger(__name__)

_FOLLOW_UP_DEPENDENCY_CUES = re.compile(
    r"\b(that|this|it|those|these|same|compare|compared|versus|vs\.?|instead|also|too|as well)\b",
    re.I,
)
_FOLLOW_UP_OPENER = re.compile(r"^\s*(and|also|what about|how about)\b", re.I)
# Short elliptical asks that need prior-turn context (not random chitchat like "hii").
_SHORT_FOLLOW_UP_CUES = re.compile(
    r"\b(list|them|those|these|more|same|details|break\s*down|export|download|csv|"
    r"from\s+which|which\s+(departments?|depts?)|"
    r"by\s+(department|dept|grade|status|family|year)|inactive|active|total)\b",
    re.I,
)


def _looks_context_dependent(question: str) -> bool:
    """Heuristic gate: does this question actually need prior-turn context?

    A fully self-contained question (its own subject, metric, time range) must
    pass through unchanged even when history exists — only elliptical/referential
    phrasing should trigger the LLM condensation call below.
    """
    q = (question or "").strip()
    if not q:
        return False
    # Greetings / chitchat must never be rewritten into the prior analytics question.
    if is_greeting(q):
        return False
    if _FOLLOW_UP_DEPENDENCY_CUES.search(q):
        return True
    if _FOLLOW_UP_OPENER.match(q):
        return True
    # Short messages only if they look like real follow-ups (e.g. "list them"),
    # not typos/chitchat that would otherwise get rewritten into the last HR ask.
    if len(q.split()) <= 5 and _SHORT_FOLLOW_UP_CUES.search(q):
        return True
    return False

_WORD_TO_NUM = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "twelve": 12,
}


def parse_top_n(question: str, *, default: int = 10, max_n: int = 25) -> int:
    """Read 'top 5' / 'top five' from the question; otherwise use default."""
    q = (question or "").lower()
    match = re.search(r"\btop\s+(\d{1,2})\b", q)
    if match:
        return max(1, min(int(match.group(1)), max_n))
    match = re.search(r"\btop\s+(one|two|three|four|five|six|seven|eight|nine|ten|twelve)\b", q)
    if match:
        return max(1, min(_WORD_TO_NUM[match.group(1)], max_n))
    return default


# Scope markers that must not be injected by intent rewrite.
_SCOPE_MARKERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("active", re.compile(r"\bactive\b", re.I)),
    ("inactive", re.compile(r"\binactive\b", re.I)),
    ("terminated", re.compile(r"\bterminat", re.I)),
    ("this_month", re.compile(r"\b(this|current)\s+month\b", re.I)),
    ("this_year", re.compile(r"\b(this|current)\s+year\b", re.I)),
    ("last_year", re.compile(r"\blast\s+year\b", re.I)),
    ("highest", re.compile(r"\b(highest|most|largest|top)\b", re.I)),
    ("lowest", re.compile(r"\b(lowest|fewest|smallest|least|bottom)\b", re.I)),
    ("headcount", re.compile(r"\bheadcount\b", re.I)),
)


def intent_preserves_scope(original: str, rewritten: str) -> bool:
    """True when rewritten does not introduce scope filters absent from original."""
    src = (original or "").strip()
    dst = (rewritten or "").strip()
    if not dst:
        return False
    for _name, pattern in _SCOPE_MARKERS:
        if pattern.search(dst) and not pattern.search(src):
            return False
    return True


def _question_needs_llm_rewrite(question: str) -> bool:
    """Only call Bedrock when spelling/grammar looks noisy."""
    q = (question or "").strip()
    if len(q) < 8:
        return False
    if re.search(r"[?]{2,}|[!]{2,}", q):
        return True
    if re.search(r"\b\w{1,2}\b.*\b\w{1,2}\b.*\b\w{1,2}\b", q) and len(q.split()) <= 6:
        return True
    # Obvious typo patterns / jammed words
    if re.search(r"[a-z]{12,}", q.lower()) or re.search(r"\b(hte|teh|employes|vacancys)\b", q, re.I):
        return True
    local = normalize_phrasing(q)
    return bool(local) and local.lower() != q.lower() and len(set(local.split()) ^ set(q.lower().split())) >= 2


def _normalize_intent(question: str) -> str:
    """Light cleanup only — never inject Active / time / ranking filters.

    Synonym expansion is for guardrails matching, not GraphRAG wording.
    """
    original = (question or "").strip()
    if not original:
        return original

    # Prefer the original for GraphRAG when the question is already clear.
    if not _question_needs_llm_rewrite(original):
        return original

    local = normalize_phrasing(original) or original
    baseline = local if intent_preserves_scope(original, local) else original

    try:
        import boto3

        model_id = os.environ.get(
            "BEDROCK_MODEL_ID",
            "us.anthropic.claude-haiku-4-5-20251001-v1:0",
        )
        region = os.environ.get("AWS_REGION", "us-west-2")
        client = boto3.client("bedrock-runtime", region_name=region)
        prompt = (
            "Rewrite the user question into ONE clear executive HR analytics question.\n"
            "Fix spelling and grammar ONLY.\n"
            "Preserve the original meaning EXACTLY.\n"
            "Do NOT add words like active, inactive, terminated, headcount, "
            "this month, this year, highest, lowest, most, or fewest "
            "unless they already appear in the user question.\n"
            "Do not add filters, names, departments, or metrics that were not implied.\n"
            "Output only the rewritten question, nothing else.\n\n"
            f"User question: {original}\n"
        )
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 120,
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
            rewritten = (content[0].get("text") or "").strip().strip('"').strip("'")
            if (
                rewritten
                and len(rewritten) <= 240
                and intent_preserves_scope(original, rewritten)
            ):
                return rewritten
            logger.info("Intent rewrite rejected (scope injection or empty)")
    except Exception as exc:  # noqa: BLE001
        logger.info("Intent normalize skipped (%s)", exc)
    return baseline


_CONDENSE_PROMPT = """You are helping an HR analytics chatbot understand a follow-up question.

Given the recent conversation and the user's latest message, rewrite the latest message as
ONE standalone question that captures the same intent.

Rules:
- If the latest message is a greeting or chitchat (hi, hello, thanks, what can you do),
  return it UNCHANGED — never rewrite it into a prior analytics question.
- If the latest message already names its own complete subject, metric, and time range,
  return it UNCHANGED — even if the conversation was previously about something else.
  Example: if the conversation was about Finance and Engineering headcount, and the latest
  message is "How many employees were on leave in July 2025?", return it UNCHANGED. That
  question is already complete on its own; do NOT attach Finance/Engineering to it.
- Only carry over scope (metric, org area, time period, active/inactive, ranking direction)
  when the latest message is clearly elliptical and depends on it — never invent a new
  filter, department, job family, date, or number that wasn't discussed.
- Resolve pronouns and references ("that", "it", "those", "same for X", "what about Y",
  "break it down by Z") using the conversation.
- Output ONLY the rewritten question text, nothing else — no quotes, no preamble.

Conversation so far:
{history_block}

Latest message: {question}
"""


def _condense_follow_up(question: str, history: list[dict[str, Any]]) -> str:
    """Use the recent conversation to expand a context-dependent follow-up.

    Cheap regex cases are handled by resolve_follow_up() before this is called;
    this covers everything else a real multi-turn conversation can throw at it
    (pronouns, implicit scope, "break that down by department", etc.).
    """
    if not history:
        return question
    history_block = "\n".join(
        f"{turn.get('role', '').capitalize()}: {turn.get('content', '')}" for turn in history
    )
    try:
        import boto3

        model_id = os.environ.get(
            "BEDROCK_MODEL_ID", "us.anthropic.claude-haiku-4-5-20251001-v1:0"
        )
        region = os.environ.get("AWS_REGION", "us-west-2")
        client = boto3.client("bedrock-runtime", region_name=region)
        prompt = _CONDENSE_PROMPT.format(history_block=history_block, question=question)
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 120,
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
            rewritten = (content[0].get("text") or "").strip().strip('"').strip("'")
            if rewritten and len(rewritten) <= 240:
                return rewritten
    except Exception as exc:  # noqa: BLE001
        logger.info("Follow-up condensation skipped (%s)", exc)
    return question


def _attach_decision_meta(
    payload: dict[str, Any],
    *,
    original: str,
    decision: dict[str, Any],
    normalized: str | None = None,
) -> dict[str, Any]:
    payload["question"] = original
    if normalized:
        payload["normalized_question"] = normalized
    if decision.get("match"):
        payload["match"] = decision["match"]
    if decision.get("score") is not None:
        payload["score"] = decision["score"]
    if decision.get("resolved_metric"):
        payload["resolved_metric"] = decision["resolved_metric"]
    if decision.get("suggestions") and not payload.get("suggestions"):
        payload["suggestions"] = decision["suggestions"]
    payload.setdefault("source", "graphrag")
    return payload


def ask_question(question: str, history: list[dict] | None = None) -> dict[str, Any]:
    """Answer via GraphRAG only. Catalog Cypher is not used for Ask AI answers."""
    original = (question or "").strip()

    # Guard greetings / empty on the raw message BEFORE history rewrite. Otherwise a
    # short "Hi" looks context-dependent (≤5 words) and condensation turns it into
    # the prior payroll/headcount question.
    early = evaluate_question(original)
    if not early["allowed"] and early.get("refuse_kind") in {"greeting", "empty"}:
        return {
            "question": original,
            "answer": early["reason"],
            "cypher": "",
            "rows": [],
            "rows_returned": 0,
            "latency_ms": 0,
            "refused": True,
            "source": "guardrails",
            "match": early.get("match"),
            "score": early.get("score", 0.0),
            "suggestions": [],
            "refuse_kind": early.get("refuse_kind"),
        }

    working_input = resolve_follow_up(original, history)
    if working_input == original and history and _looks_context_dependent(original):
        # Cheap regex cues didn't match — fall back to LLM condensation so genuine
        # multi-turn follow-ups (not just the ~5 canned patterns) still resolve.
        # Gated so a fully standalone new question is never rescoped to old context.
        working_input = _condense_follow_up(original, history)
    decision = evaluate_question(working_input)

    if not decision["allowed"]:
        return {
            "question": original,
            "answer": decision["reason"],
            "cypher": "",
            "rows": [],
            "rows_returned": 0,
            "latency_ms": 0,
            "refused": True,
            "source": "guardrails",
            "match": decision.get("match"),
            "score": decision.get("score", 0.0),
            "suggestions": [],
            "refuse_kind": decision.get("refuse_kind"),
            "resolved_question": working_input if working_input != original else None,
        }

    normalized = _normalize_intent(working_input)
    working = normalized or working_input

    try:
        from phase3.graphrag.pipeline import run_question

        result = run_question(working)
        result["refused"] = False
        result.setdefault("source", "graphrag")
        if "rows" not in result:
            result["rows"] = []

        result["suggestions"] = []
        meta = _attach_decision_meta(
            result,
            original=original,
            decision=decision,
            normalized=normalized if normalized != original else None,
        )
        if working_input != original:
            meta["resolved_question"] = working_input
        # Never attach post-answer suggestion chips (landing starters only).
        meta["suggestions"] = []
        return meta
    except Exception as exc:  # noqa: BLE001
        logger.exception("Ask AI GraphRAG failed")
        detail = str(exc)
        if "Invalid input" in detail or "NEO4J" in detail.upper() or "Neo4j" in type(exc).__name__:
            answer = "I couldn't run that against the graph right now."
        elif "bedrock" in detail.lower() or "aws" in detail.lower() or "token" in detail.lower():
            answer = "Bedrock is temporarily unavailable. Please retry after checking AWS credentials."
        else:
            answer = "Something went wrong answering that question."
        payload = {
            "question": original,
            "answer": answer,
            "cypher": "",
            "rows": [],
            "rows_returned": 0,
            "latency_ms": 0,
            "refused": False,
            "error": True,
            "source": "graphrag",
            "suggestions": [],
            "match": decision.get("match"),
        }
        if working_input != original:
            payload["resolved_question"] = working_input
        return payload


def suggested_questions() -> list[str]:
    catalog = load_catalog()
    return list(catalog.get("suggested_questions", []))
