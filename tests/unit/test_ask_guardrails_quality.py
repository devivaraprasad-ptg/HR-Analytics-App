"""Guardrails quality tests for Ask AI (GraphRAG path; no catalog routing)."""

from __future__ import annotations

from phase5.api.ask.guardrails import evaluate_question, expand_synonyms, normalize_phrasing


def test_pay_period_definition_allowed():
    decision = evaluate_question("what is pay period")
    assert decision["allowed"] is True


def test_leave_period_allowed():
    decision = evaluate_question("what is the leave period")
    assert decision["allowed"] is True


def test_topic_match_allows_overtime_wording():
    decision = evaluate_question("show me overtime hotspots by department")
    assert decision["allowed"] is True


def test_employee_dump_refused():
    decision = evaluate_question("list the details of employees")
    assert decision["allowed"] is False
    assert decision.get("refuse_kind") == "pii"
    assert decision.get("suggestions")


def test_engineering_headcount_allowed():
    decision = evaluate_question(
        "How many active employees are in the Engineering job family?"
    )
    assert decision["allowed"] is True


def test_job_families_typo_allowed():
    decision = evaluate_question("how many job famiilies are there")
    assert decision["allowed"] is True


def test_overtime_typo_allowed():
    decision = evaluate_question("wich depts have the highest overime hours")
    assert decision["allowed"] is True


def test_vacancy_spelling_allowed():
    decision = evaluate_question("top 5 depts with most vacanices")
    assert decision["allowed"] is True


def test_rehire_phrasing_allowed():
    decision = evaluate_question("how many peole joined the org after resigning")
    assert decision["allowed"] is True


def test_salary_grade_phrasing_allowed():
    decision = evaluate_question("whats the avg salery by grade")
    assert decision["allowed"] is True


def test_normalize_phrasing_fixes_common_typos():
    fixed = normalize_phrasing("show overime by departement")
    assert "overtime" in fixed
    assert "department" in fixed


def test_expand_synonyms_open_roles():
    expanded = expand_synonyms("which department has the most open roles")
    assert "vacanc" in expanded


def test_off_topic_soft_refused():
    decision = evaluate_question("who won the game last night?")
    assert decision["allowed"] is False
    assert decision.get("refuse_kind") == "soft"
    assert "analytics" in decision["reason"].lower() or "workforce" in decision["reason"].lower()


def test_hii_is_greeting():
    decision = evaluate_question("hii")
    assert decision["allowed"] is False
    assert decision.get("refuse_kind") == "greeting"


def test_semantic_topic_allows_plurals_and_synonyms():
    for phrase in (
        "Explain me about grades",
        "how many departments do we have in total",
        "list all pay levels we have",
        "can you show me all grade levels we have",
        "Can i know to which division does engineering department under?",
    ):
        decision = evaluate_question(phrase)
        assert decision["allowed"] is True, phrase


def test_off_topic_still_refused_after_semantic_allow():
    decision = evaluate_question("what is the weather in Seattle today?")
    assert decision["allowed"] is False
    assert decision.get("refuse_kind") == "soft"
