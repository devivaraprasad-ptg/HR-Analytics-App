"""Greetings must not be rewritten into the prior analytics question via history."""

from __future__ import annotations

from phase5.api.ask import service as ask_service


def test_hi_with_history_stays_greeting(monkeypatch):
    called = {"condense": False, "graphrag": False}

    def _fake_condense(q: str, _history):
        called["condense"] = True
        return "What is the company gross pay for this month?"

    def _fake_run(_q: str):
        called["graphrag"] = True
        return {
            "question": _q,
            "answer": "should not run",
            "cypher": "MATCH (n) RETURN n",
            "rows": [],
            "rows_returned": 0,
            "latency_ms": 1,
            "source": "graphrag",
        }

    monkeypatch.setattr(ask_service, "_condense_follow_up", _fake_condense)
    monkeypatch.setattr("phase3.graphrag.pipeline.run_question", _fake_run)

    history = [
        {"role": "user", "content": "What is the company gross pay for this month?"},
        {"role": "assistant", "content": "The company gross pay is $9M."},
    ]
    result = ask_service.ask_question("Hi", history)
    assert result["refused"] is True
    assert result["refuse_kind"] == "greeting"
    assert result["source"] == "guardrails"
    assert called["condense"] is False
    assert called["graphrag"] is False
    assert "gross" not in result["answer"].lower()


def test_looks_context_dependent_skips_greetings():
    assert ask_service._looks_context_dependent("Hi") is False
    assert ask_service._looks_context_dependent("hii") is False
    assert ask_service._looks_context_dependent("thanks") is False
    assert ask_service._looks_context_dependent("I said hi") is False
    assert ask_service._looks_context_dependent("asdf") is False
    assert ask_service._looks_context_dependent("list them") is True


def test_off_topic_refuses_without_graphrag(monkeypatch):
    called = {"graphrag": False}

    def _fake_run(_q: str):
        called["graphrag"] = True
        return {"answer": "nope", "cypher": "MATCH (n) RETURN n", "rows": [], "rows_returned": 0}

    monkeypatch.setattr("phase3.graphrag.pipeline.run_question", _fake_run)
    result = ask_service.ask_question("who won the game last night?")
    assert result["refused"] is True
    assert result["refuse_kind"] == "soft"
    assert "HR" in result["answer"] or "workforce" in result["answer"].lower()
    assert result.get("cypher") == ""
    assert called["graphrag"] is False
