"""Ask AI exception path returns a clean error (no NameError / Wrong query)."""

from __future__ import annotations

from phase5.api.ask import service as ask_service


def test_ask_question_exception_returns_clean_error(monkeypatch):
    monkeypatch.setattr(
        "phase5.api.ask.service.evaluate_question",
        lambda _q: {
            "allowed": True,
            "match": "topic",
            "score": 0.6,
            "suggestions": ["What is the average base salary by grade?"],
        },
    )
    monkeypatch.setattr("phase5.api.ask.service._normalize_intent", lambda q: q)

    def _boom(_q: str):
        raise RuntimeError("Bedrock token expired")

    monkeypatch.setattr("phase3.graphrag.pipeline.run_question", _boom)

    result = ask_service.ask_question("Which departments have the highest overtime?")
    assert result["error"] is True
    assert result["refused"] is False
    assert result["answer"] != "Wrong query"
    assert "Bedrock" in result["answer"] or "unavailable" in result["answer"].lower()
    assert result["suggestions"] == []
