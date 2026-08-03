"""Lightweight checks for Ask AI table / export intent (mirrors web askIntent.ts)."""

from __future__ import annotations

import re

_TABLE_VIEW_RE = re.compile(
    r"\b(table|tables|in\s+a\s+table|as\s+a\s+table|show\s+(me\s+)?(a\s+)?table|"
    r"tabular|spreadsheet)\b",
    re.I,
)

_EXPORT_OR_LIST_RE = re.compile(
    r"\b(list(\s+down)?|list\s+out|export|download|csv|full\s+list|show\s+all|dump)\b",
    re.I,
)


def wants_data_view(question: str | None) -> bool:
    q = (question or "").strip()
    if not q:
        return False
    return bool(_TABLE_VIEW_RE.search(q))


def wants_export(question: str | None) -> bool:
    q = (question or "").strip()
    if not q:
        return False
    return bool(_EXPORT_OR_LIST_RE.search(q) or _TABLE_VIEW_RE.search(q))


def should_offer_export(
    *,
    question: str | None,
    row_count: int,
    rows_returned: int | None = None,
) -> bool:
    if row_count <= 0:
        return False
    if wants_export(question):
        return True
    if rows_returned is not None and rows_returned > row_count:
        return True
    if row_count >= 5:
        return True
    return False


def test_wants_data_view_true_for_table_asks():
    assert wants_data_view("show me a table of headcount by department")
    assert wants_data_view("give the overtime results as a table")
    assert wants_data_view("tabular breakdown by department")


def test_wants_data_view_false_unless_table_requested():
    assert not wants_data_view("How many active employees are in Engineering?")
    assert not wants_data_view("What is the company gross pay for this year?")
    assert not wants_data_view("export the list as csv")
    assert not wants_data_view("break down overtime by department")
    assert not wants_data_view("show me the list of departments")


def test_wants_export_for_list_and_csv():
    assert wants_export("list down the top managers by span")
    assert wants_export("export the list as csv")
    assert wants_export("download the full list")
    assert wants_export("show me a table of headcount by department")


def test_should_offer_export_rules():
    assert should_offer_export(question="list departments", row_count=5)
    assert should_offer_export(question="headcount?", row_count=10, rows_returned=50)
    assert should_offer_export(question="on leave by dept", row_count=12)
    assert not should_offer_export(question="headcount by dept", row_count=3)
    assert not should_offer_export(question="different roles in engineering?", row_count=2)
    assert not should_offer_export(question="how many employees?", row_count=1)
    assert not should_offer_export(question="list departments", row_count=0)
