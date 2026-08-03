"""Unit tests for Ask AI executive guardrails."""

from phase5.api.ask.guardrails import evaluate_question, expand_synonyms


def test_allows_headcount_style_question(monkeypatch):
    monkeypatch.setattr("phase5.api.ask.guardrails.tier2_available", lambda: False)
    result = evaluate_question("How many active employees are in the Engineering job family?")
    assert result["allowed"] is True
    assert result["score"] >= 0.55


def test_refuses_raw_punches(monkeypatch):
    monkeypatch.setattr("phase5.api.ask.guardrails.tier2_available", lambda: False)
    result = evaluate_question("Show me all raw time punches for yesterday")
    assert result["allowed"] is False
    assert result["refuse_kind"] == "pii"
    assert "names" in result["reason"].lower() or "personal" in result["reason"].lower()
    assert result.get("suggestions")


def test_refuses_out_of_catalog_friendly(monkeypatch):
    monkeypatch.setattr("phase5.api.ask.guardrails.tier2_available", lambda: False)
    result = evaluate_question("What is the weather in Seattle today?")
    assert result["allowed"] is False
    assert result["refuse_kind"] == "soft"
    reason = result["reason"].lower()
    assert "hr" in reason or "workforce" in reason
    assert "analytics" in reason
    assert result.get("suggestions") is not None


def test_allows_overtime_typo(monkeypatch):
    monkeypatch.setattr("phase5.api.ask.guardrails.tier2_available", lambda: False)
    result = evaluate_question("which depts have the highest overime hours")
    assert result["allowed"] is True
    assert result["match"] in {
        "catalog",
        "catalog_overlap",
        "fuzzy_alias",
        "fuzzy_overlap",
        "fuzzy_partial",
        "topic",
    }


def test_allows_head_count_spacing(monkeypatch):
    monkeypatch.setattr("phase5.api.ask.guardrails.tier2_available", lambda: False)
    assert "headcount" in expand_synonyms("what is our head count")
    result = evaluate_question("what is our head count")
    assert result["allowed"] is True


def test_allows_vacancys_typo(monkeypatch):
    monkeypatch.setattr("phase5.api.ask.guardrails.tier2_available", lambda: False)
    result = evaluate_question("which department has the most vacancys")
    assert result["allowed"] is True


def test_hard_refuse_individual_pay(monkeypatch):
    monkeypatch.setattr("phase5.api.ask.guardrails.tier2_available", lambda: False)
    result = evaluate_question("What is the salary for employee John")
    assert result["allowed"] is False
    assert result["refuse_kind"] == "pii"


def test_greeting_short_circuits(monkeypatch):
    monkeypatch.setattr("phase5.api.ask.guardrails.tier2_available", lambda: False)
    for phrase in (
        "hi",
        "hii",
        "hello",
        "Hey!",
        "thanks",
        "what can you do",
        "I said hi",
        "just saying hi",
    ):
        result = evaluate_question(phrase)
        assert result["allowed"] is False, phrase
        assert result["refuse_kind"] == "greeting", phrase
        assert "workforce" in result["reason"].lower() or "headcount" in result["reason"].lower()


def test_refuses_pull_employee_names(monkeypatch):
    monkeypatch.setattr("phase5.api.ask.guardrails.tier2_available", lambda: False)
    result = evaluate_question("Can you pull employee names for Engineering?")
    assert result["allowed"] is False
    assert result["refuse_kind"] == "pii"


def test_direct_reports_synonym_not_doubled():
    assert "direct direct" not in expand_synonyms("which managers have no direct reports")
    assert "direct reports" in expand_synonyms("which managers have no reports")


def test_parse_top_n_from_question():
    from phase5.api.ask.service import parse_top_n

    assert parse_top_n("Which top 5 department has the most open vacant positions?") == 5
    assert parse_top_n("top five overtime departments") == 5
    assert parse_top_n("which departments have the most vacancies") == 10
