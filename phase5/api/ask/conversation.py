"""Short-term conversation helpers for Ask AI follow-ups."""

from __future__ import annotations

import re
from typing import Any

MAX_HISTORY_TURNS = 20

_FOLLOW_UP_CUES = re.compile(
    r"^\s*("
    r"yes|yeah|yep|yup|sure|ok|okay|please|do\s+it|"
    r"more|give\s+me\s+more|tell\s+me\s+more|go\s+on|"
    r"list(\s+(them|those|these|it|all|out))?|"
    r"inactive\??|"
    r"active\??|"
    r"total(\s+how\s+many)?(\s+employees?)?\??|"
    r"(from\s+)?which\s+(departments?|depts?|job\s*families|grades?|statuses?)|"
    r"by\s+(department|dept|job\s*family|grade|status)|"
    r"break(\s+it)?\s+down(\s+by\s+\w+)?|"
    r"per\s+(department|dept|family|grade)|"
    r"and\s+for\s+.+"
    r"|what\s+about\s+.+"
    r"|how\s+about\s+.+"
    r"|same\s+for\s+.+"
    r"|also\s+.+"
    r")[\s?.!]*$",
    re.I,
)

_BARE_AFFIRM = re.compile(
    r"^\s*(yes|yeah|yep|yup|sure|ok|okay|please|do\s+it)[\s?.!]*$",
    re.I,
)

_LIST_FOLLOW = re.compile(
    r"^\s*list(\s+(them|those|these|it|all|out))?[\s?.!]*$",
    re.I,
)

_INACTIVE_FOLLOW = re.compile(r"^\s*inactive\??[\s!.]*$", re.I)
_ACTIVE_FOLLOW = re.compile(r"^\s*active\??[\s!.]*$", re.I)
_TOTAL_FOLLOW = re.compile(
    r"^\s*total(\s+how\s+many)?(\s+employees?)?\??[\s!.]*$",
    re.I,
)

_BREAKDOWN_FOLLOW = re.compile(
    r"^\s*("
    r"(from\s+)?which\s+(departments?|depts?|job\s*families|grades?|statuses?)|"
    r"by\s+(department|dept|job\s*family|grade|status)|"
    r"break(\s+it)?\s+down(\s+by\s+\w+)?|"
    r"per\s+(department|dept|family|grade)"
    r")[\s?.!]*$",
    re.I,
)

_SCOPE_SWAP = re.compile(
    r"^\s*(and\s+for|what\s+about|how\s+about|same\s+for|also)\s+(.+?)[\s?.!]*$",
    re.I,
)


def clamp_history(history: list[dict[str, Any]] | None, *, max_turns: int = MAX_HISTORY_TURNS) -> list[dict[str, str]]:
    """Keep the last N valid {role, content} turns."""
    if not history:
        return []
    cleaned: list[dict[str, str]] = []
    for turn in history:
        if not isinstance(turn, dict):
            continue
        role = str(turn.get("role") or "").strip().lower()
        content = str(turn.get("content") or "").strip()
        if role not in {"user", "assistant"} or not content:
            continue
        cleaned.append({"role": role, "content": content})
    if len(cleaned) > max_turns:
        return cleaned[-max_turns:]
    return cleaned


def is_follow_up(question: str) -> bool:
    text = (question or "").strip()
    if not text or len(text) > 120:
        return False
    return bool(_FOLLOW_UP_CUES.match(text))


def _last_user_question(history: list[dict[str, str]]) -> str | None:
    for turn in reversed(history):
        if turn["role"] == "user":
            return turn["content"]
    return None


def _replace_org_slice(prior: str, new_slice: str) -> str:
    """Swap a common org-area token in the prior question for a new one."""
    slice_clean = new_slice.strip().rstrip("?.!")
    if not slice_clean:
        return prior
    patterns = [
        r"\bEngineering\b",
        r"\bFinance\b",
        r"\bSales\b",
        r"\bMarketing\b",
        r"\bOperations\b",
        r"\bLegal\b",
        r"\bProduct\b",
        r"\bData\b",
        r"\bIT\b",
        r"\bAdmin\b",
        r"\bHR\b",
        r"\bCustomer Success\b",
    ]
    for pattern in patterns:
        if re.search(pattern, prior, flags=re.I):
            return re.sub(pattern, slice_clean, prior, count=1, flags=re.I)
    # If no known token, append the slice as a scoped ask.
    base = prior.rstrip("?.! ")
    return f"{base} for {slice_clean}?"


def _swap_status_ask(prior: str, status_phrase: str) -> str:
    """Rewrite a prior headcount ask toward active / inactive / total (all statuses)."""
    base = prior.rstrip("?.! ")
    # Strip an existing status word so we don't stack "inactive active…".
    cleaned = re.sub(
        r"\b(active|inactive|total)\b",
        "",
        base,
        flags=re.I,
    )
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,")
    if re.search(r"\bhow many\b", cleaned, flags=re.I):
        return re.sub(
            r"\bhow many\b",
            f"How many {status_phrase}",
            cleaned,
            count=1,
            flags=re.I,
        )
    return f"How many {status_phrase} employees for: {cleaned}?"


def _to_list_ask(prior: str) -> str:
    """Turn a count-style prior question into an explicit employee list ask."""
    base = prior.rstrip("?.! ")
    listed = re.sub(
        r"^\s*how many\b",
        "List",
        base,
        count=1,
        flags=re.I,
    )
    listed = re.sub(r"\bemployees?\s+are\s+in\b", "employees in", listed, flags=re.I)
    if listed == base:
        listed = f"List employees for: {base}"
    return (
        f"{listed} — return employment_id, job title, and worker_status "
        f"(do not only return a count)"
    )


def _to_breakdown_ask(prior: str, text: str) -> str:
    """Expand 'from which departments' into a full breakdown question."""
    dim = "department"
    lower = text.lower()
    if re.search(r"job\s*famil|families", lower):
        dim = "job family"
    elif re.search(r"grade", lower):
        dim = "grade"
    elif re.search(r"status", lower):
        dim = "worker status"
    base = prior.rstrip("?.! ")
    return (
        f"{base} — break down by {dim}: return each {dim} and the employee count, "
        f"ordered highest first (include all groups, not only the top few)"
    )


def resolve_follow_up(question: str, history: list[dict[str, Any]] | None) -> str:
    """Expand a short follow-up into a standalone question using recent history.

    Returns the original question when expansion is not applicable.
    """
    text = (question or "").strip()
    turns = clamp_history(history)
    if not text or not turns or not is_follow_up(text):
        return text

    prior = _last_user_question(turns)
    if not prior:
        return text

    if _BARE_AFFIRM.match(text) or re.match(r"^\s*(more|give\s+me\s+more|tell\s+me\s+more|go\s+on)[\s?.!]*$", text, re.I):
        # Affirmative / "more" → restate the prior question (standalone, cacheable).
        return prior

    if _LIST_FOLLOW.match(text):
        return _to_list_ask(prior)

    if _INACTIVE_FOLLOW.match(text):
        return _swap_status_ask(prior, "inactive")

    if _ACTIVE_FOLLOW.match(text):
        return _swap_status_ask(prior, "active")

    if _TOTAL_FOLLOW.match(text):
        return _swap_status_ask(prior, "total (all statuses)")

    if _BREAKDOWN_FOLLOW.match(text):
        return _to_breakdown_ask(prior, text)

    scope = _SCOPE_SWAP.match(text)
    if scope:
        return _replace_org_slice(prior, scope.group(2))

    return text
