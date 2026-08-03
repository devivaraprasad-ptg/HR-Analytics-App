"""Deterministic question↔Cypher fidelity checks (GraphRAG post-generate gate)."""

from __future__ import annotations

import re
from typing import Any

# Word-boundary "active" that is not part of inactive/deactivate/etc.
_ACTIVE_WORKFORCE = re.compile(
    r"(?<![a-z])active(?![a-z])",
    re.I,
)
_INACTIVE = re.compile(r"\binactive\b", re.I)
_JOB_FAMILY = re.compile(r"\bjob\s*famil", re.I)
_ENGINEERING = re.compile(r"\bengineering\b", re.I)
_DEPARTMENT_SIGNAL = re.compile(r"\bdepartments?\b|\bdepts?\b", re.I)
_DIVISION_SIGNAL = re.compile(r"\bdivisions?\b", re.I)
_DEPARTMENT_LABEL = re.compile(r"\bDepartment\b")
_DIVISION_LABEL = re.compile(r"\bDivision\b")
_HIGHEST = re.compile(r"\b(highest|most|largest|top)\b", re.I)
_LOWEST = re.compile(r"\b(lowest|fewest|smallest|least|bottom)\b", re.I)
_THIS_YEAR = re.compile(r"\b(this|current)\s+year\b", re.I)
_THIS_MONTH = re.compile(r"\b(this|current)\s+month\b", re.I)
_ORDER_DESC = re.compile(r"\bORDER\s+BY\b[\s\S]*?\bDESC\b", re.I)
_ORDER_ASC = re.compile(r"\bORDER\s+BY\b[\s\S]*?\bASC\b", re.I)
_WORKER_ACTIVE = re.compile(
    r"worker_status\s*=\s*['\"]Active['\"]|worker_status\s*:\s*['\"]Active['\"]",
    re.I,
)
_JOB_FAMILY_LABEL = re.compile(r"\bJobFamily\b")
_YEAR_FILTER = re.compile(r"\.year\b|date\(\)\.year|year\s*\(", re.I)
_MONTH_FILTER = re.compile(r"\.month\b|date\(\)\.month|truncate\s*\(\s*['\"]month['\"]", re.I)
_REHIRE = re.compile(r"\b(rehire|rehired|boomerang)\b", re.I)
_LEAVE_OR_ABSENCE = re.compile(r"\bon\s+leave\b|\babsence(?:s)?\b|\bleave\s+request|\btime\s+off\b|\bPTO\b", re.I)
_TERMINATED_STATUS = re.compile(
    r"worker_status\s*=\s*['\"]Terminated['\"]|"
    r"worker_status\s*:\s*['\"]Terminated['\"]",
    re.I,
)
_TERMINATION_DATE = re.compile(r"\btermination_date\b", re.I)
_HIRE_AFTER_TERM = re.compile(
    r"hire_date[^\n]{0,80}termination_date|"
    r"termination_date[^\n]{0,80}hire_date",
    re.I | re.S,
)
_HEADCOUNTISH = re.compile(
    r"\b("
    r"headcount|workforce|"
    r"(?:how\s+many|number\s+of)\s+(?:active\s+)?(?:employees?|people|staff|workers?)|"
    r"employees?\s+in\b|"
    r"people\s+(?:in|were|have|got)\b|"
    r"largest\s+workforce"
    r")\b",
    re.I,
)
_ALL_STATUSES = re.compile(
    r"\b("
    r"all\s+statuses|including\s+all|including\s+terminated|"
    r"active\s+and\s+inactive|active\s+versus\s+inactive|by\s+status|"
    r"workforce\s+mix"
    r")\b",
    re.I,
)


def check_question_cypher_fidelity(question: str, cypher: str) -> tuple[bool, list[str]]:
    """Return (ok, violation_codes) for generated Cypher vs user question signals."""
    q = question or ""
    c = cypher or ""
    violations: list[str] = []

    if not c.strip():
        return False, ["empty_cypher"]

    if _REHIRE.search(q):
        if not _TERMINATED_STATUS.search(c):
            violations.append("rehire_missing_terminated")
        if not _TERMINATION_DATE.search(c):
            violations.append("rehire_missing_termination_date")
        if not _HIRE_AFTER_TERM.search(c):
            violations.append("rehire_missing_hire_after_term")

    wants_inactive = bool(_INACTIVE.search(q))
    wants_active = bool(_ACTIVE_WORKFORCE.search(q)) and not wants_inactive
    # Default headcount / workforce counts use Active unless the user asked for all statuses.
    default_active_headcount = (
        bool(_HEADCOUNTISH.search(q))
        and not wants_inactive
        and not _ALL_STATUSES.search(q)
        and not _REHIRE.search(q)
        and not _LEAVE_OR_ABSENCE.search(q)
    )

    if (wants_active or default_active_headcount) and not _WORKER_ACTIVE.search(c):
        violations.append("missing_active_filter")

    if wants_inactive and _WORKER_ACTIVE.search(c):
        has_non_active = bool(
            re.search(
                r"inactive|Terminated|terminated|"
                r"worker_status\s*<>\s*['\"]Active['\"]|"
                r"worker_status\s*!=\s*['\"]Active['\"]|"
                r"NOT\s*\(.*Active|"
                r"worker_status\s+IN\s*\([^)]*Inactive",
                c,
                re.I,
            )
        )
        if not has_non_active:
            violations.append("inactive_but_active_only")

    # JobFamily is required only when the user asked about a job family, or named
    # Engineering without calling it a department/division (legacy family default).
    wants_job_family = bool(_JOB_FAMILY.search(q)) or (
        bool(_ENGINEERING.search(q))
        and not _DEPARTMENT_SIGNAL.search(q)
        and not _DIVISION_SIGNAL.search(q)
    )
    if wants_job_family:
        if not _JOB_FAMILY_LABEL.search(c):
            violations.append("missing_job_family")
        elif _ENGINEERING.search(q) and "engineering" not in c.lower():
            violations.append("missing_engineering_predicate")

    if _DIVISION_SIGNAL.search(q) and not _DIVISION_LABEL.search(c):
        violations.append("missing_division")
    if (
        _DEPARTMENT_SIGNAL.search(q)
        and _DIVISION_SIGNAL.search(q)
        and not _DEPARTMENT_LABEL.search(c)
    ):
        violations.append("missing_department")

    # Ranking direction: prefer lowest/fewest over highest when both appear (rare).
    wants_low = bool(_LOWEST.search(q))
    wants_high = bool(_HIGHEST.search(q)) and not wants_low
    if wants_high and not _ORDER_DESC.search(c):
        violations.append("missing_order_desc")
    if wants_low and not _ORDER_ASC.search(c):
        # ASC may be omitted if ORDER BY col alone defaults ASC — require ASC or lack of DESC
        if _ORDER_DESC.search(c):
            violations.append("wrong_order_desc_for_lowest")
        elif not re.search(r"\bORDER\s+BY\b", c, re.I):
            violations.append("missing_order_asc")

    wants_year = bool(_THIS_YEAR.search(q)) and not _THIS_MONTH.search(q)
    if wants_year:
        if not _YEAR_FILTER.search(c):
            violations.append("missing_year_filter")
        # Invented month on a year-only question
        if _MONTH_FILTER.search(c) and not _THIS_MONTH.search(q):
            violations.append("invented_month_filter")

    return (len(violations) == 0), violations


def fidelity_retry_hint(violations: list[str]) -> str:
    """Structured hint appended to the question for one Text2Cypher retry."""
    tips: list[str] = []
    for code in violations:
        if code == "missing_active_filter":
            tips.append(
                "DEFAULT headcount / 'employees' / 'workforce' counts use "
                "e.worker_status = 'Active' AND Assignment.is_current = true "
                "unless the user explicitly asked for all statuses or active-vs-inactive."
            )
        elif code == "inactive_but_active_only":
            tips.append(
                "The user asked for INACTIVE employees — do NOT only keep worker_status = 'Active'."
            )
        elif code == "missing_job_family":
            tips.append(
                "The question is about a job family — traverse JobFamily via "
                "HAS_PROFILE / CLASSIFIED_AS (do not return company-wide headcount only)."
            )
        elif code == "missing_division":
            tips.append(
                "The question asks about a division — traverse "
                "LegalEntity -[:HAS_DIVISION]-> Division -[:HAS_DEPARTMENT]-> Department "
                "(do not treat Engineering as a JobFamily when the user said department)."
            )
        elif code == "missing_department":
            tips.append(
                "The question asks about a department under a division — include "
                "Division -[:HAS_DEPARTMENT]-> Department and filter the department name."
            )
        elif code == "missing_engineering_predicate":
            tips.append(
                "Filter the Engineering job family, e.g. toLower(jf.name) CONTAINS 'engineering'."
            )
        elif code == "missing_order_desc":
            tips.append("The user asked for highest/most — use ORDER BY … DESC.")
        elif code in {"missing_order_asc", "wrong_order_desc_for_lowest"}:
            tips.append("The user asked for lowest/fewest — use ORDER BY … ASC (not DESC).")
        elif code == "missing_year_filter":
            tips.append("The user asked for this/current year — filter on year only.")
        elif code == "invented_month_filter":
            tips.append(
                "The user asked for this year (not month) — do NOT add a month filter."
            )
        elif code == "empty_cypher":
            tips.append("Previous Cypher was empty — generate a valid MATCH query.")
        elif code in {
            "rehire_missing_terminated",
            "rehire_missing_termination_date",
            "rehire_missing_hire_after_term",
        }:
            tips.append(
                "Rehire means Person with 2+ Employee spells via HAS_EMPLOYMENT, "
                "ordered by hire_date: prior.worker_status = 'Terminated', "
                "prior.termination_date IS NOT NULL, and "
                "date(rehire.hire_date) > date(prior.termination_date). "
                "NEVER count only size(employments) > 1."
            )
    joined = " ".join(tips) if tips else "Fix the Cypher to match the question filters exactly."
    return f" Fidelity retry: {joined}"


def fidelity_failure_answer(violations: list[str]) -> str:
    """User-facing message when Cypher still fails fidelity after retry."""
    return (
        "Unable to generate a graph query that matches the filters in your question "
        f"({', '.join(violations)}). "
        "Try rephrasing (for example: active vs all employees, Engineering job family, "
        "highest vs fewest). Expand Details for the Cypher trail."
    )


def fidelity_report(question: str, cypher: str) -> dict[str, Any]:
    ok, violations = check_question_cypher_fidelity(question, cypher)
    return {"ok": ok, "violations": violations}
