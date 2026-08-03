"""Unit tests for Ask AI follow-up expansion."""

from __future__ import annotations

from phase5.api.ask.conversation import is_follow_up, resolve_follow_up


def test_yes_expands_to_prior_question():
    history = [
        {"role": "user", "content": "How many active employees are in Engineering?"},
        {"role": "assistant", "content": "Engineering has 326 active employees."},
    ]
    assert resolve_follow_up("yes", history) == "How many active employees are in Engineering?"
    assert resolve_follow_up("give me more", history) == "How many active employees are in Engineering?"


def test_yes_without_history_unchanged():
    assert resolve_follow_up("yes", None) == "yes"
    assert resolve_follow_up("yes", []) == "yes"


def test_what_about_swaps_org_slice():
    history = [
        {"role": "user", "content": "What is the headcount in Engineering?"},
        {"role": "assistant", "content": "Engineering headcount is 326."},
    ]
    resolved = resolve_follow_up("what about Finance?", history)
    assert "Finance" in resolved
    assert "Engineering" not in resolved


def test_list_them_expands_using_prior_question():
    history = [
        {"role": "user", "content": "How many active employees are in Engineering?"},
        {"role": "assistant", "content": "Engineering has 326 active employees."},
    ]
    resolved = resolve_follow_up("list them", history)
    assert resolved.lower().startswith("list")
    assert "Engineering" in resolved
    assert is_follow_up("list them")


def test_inactive_and_total_follow_ups():
    history = [
        {"role": "user", "content": "How many active employees are in Engineering?"},
        {"role": "assistant", "content": "326"},
    ]
    inactive = resolve_follow_up("inactive?", history)
    assert "inactive" in inactive.lower()
    assert "Engineering" in inactive
    total = resolve_follow_up("total how many", history)
    assert "total" in total.lower() or "all statuses" in total.lower()
    assert "Engineering" in total


def test_from_which_departments_follow_up():
    history = [
        {"role": "user", "content": "How many employees are on leave?"},
        {"role": "assistant", "content": "There are 86 employees on leave."},
    ]
    resolved = resolve_follow_up("from which departments", history)
    assert "leave" in resolved.lower()
    assert "department" in resolved.lower()
    assert is_follow_up("from which departments")
