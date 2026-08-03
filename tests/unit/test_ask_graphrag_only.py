"""Ask AI always uses GraphRAG after guardrails (no catalog Cypher answers)."""

from __future__ import annotations

from phase5.api.ask import service as ask_service


def test_ask_question_refuses_before_graphrag(monkeypatch):
    monkeypatch.setattr(
        ask_service,
        "evaluate_question",
        lambda q: {
            "allowed": False,
            "reason": "refused",
            "match": "hard_refuse",
            "score": 0.0,
            "suggestions": ["active headcount"],
            "refuse_kind": "pii",
        },
    )
    called = {"graphrag": False}

    def _boom(_q: str):
        called["graphrag"] = True
        raise AssertionError("GraphRAG must not run when refused")

    monkeypatch.setattr(
        "phase3.graphrag.pipeline.run_question",
        _boom,
        raising=False,
    )

    result = ask_service.ask_question("salary of employee John")
    assert result["refused"] is True
    assert result["source"] == "guardrails"
    assert called["graphrag"] is False


def test_ask_question_always_calls_graphrag(monkeypatch):
    monkeypatch.setattr(
        ask_service,
        "evaluate_question",
        lambda q: {
            "allowed": True,
            "reason": "",
            "match": "allowed_topic",
            "score": 1.0,
            "suggestions": ["active headcount"],
        },
    )
    monkeypatch.setattr(ask_service, "_normalize_intent", lambda q: q)

    def fake_run(question: str):
        return {
            "question": question,
            "answer": "About 2,700 people are active.",
            "cypher": "MATCH (e:Employee) RETURN count(e) AS c",
            "rows_returned": 1,
            "latency_ms": 42,
            "source": "graphrag",
            "rows": [{"c": 2700}],
        }

    monkeypatch.setattr(
        "phase3.graphrag.pipeline.run_question",
        fake_run,
    )

    result = ask_service.ask_question("What is the active headcount?")
    assert result["refused"] is False
    assert result["source"] == "graphrag"
    assert "MATCH" in result["cypher"]
    assert result["latency_ms"] == 42
    assert result["suggestions"] == []
    assert "catalog" not in str(result.get("route", ""))
