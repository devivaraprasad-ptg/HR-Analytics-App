"""Ask intent normalize must not inject Active / ranking / time filters."""

from __future__ import annotations

from phase5.api.ask import service as ask_service


def test_intent_preserves_scope_rejects_active_injection():
    assert ask_service.intent_preserves_scope(
        "How many employees are in the Engineering job family?",
        "How many active employees are in the Engineering job family?",
    ) is False


def test_intent_preserves_scope_allows_same_active():
    q = "How many active employees are in Engineering?"
    assert ask_service.intent_preserves_scope(q, q) is True


def test_intent_preserves_scope_rejects_highest_injection():
    assert ask_service.intent_preserves_scope(
        "Which departments have overtime hours?",
        "Which departments have the highest overtime hours?",
    ) is False


def test_normalize_intent_keeps_employees_without_active(monkeypatch):
    monkeypatch.setattr(ask_service, "_question_needs_llm_rewrite", lambda _q: False)
    q = "How many employees are in the Engineering job family?"
    assert ask_service._normalize_intent(q) == q


def test_normalize_intent_rejects_bedrock_active_injection(monkeypatch):
    q = "How many employees are in the Engineering job family?"

    class _FakeBody:
        def read(self):
            return (
                b'{"content":[{"text":"How many active employees are in the '
                b'Engineering job family?"}]}'
            )

    class _FakeClient:
        def invoke_model(self, **_kwargs):
            return {"body": _FakeBody()}

    monkeypatch.setattr(ask_service, "_question_needs_llm_rewrite", lambda _q: True)

    import boto3

    monkeypatch.setattr(boto3, "client", lambda *a, **k: _FakeClient())
    out = ask_service._normalize_intent(q)
    assert "active" not in out.lower()
    assert "engineering" in out.lower()
