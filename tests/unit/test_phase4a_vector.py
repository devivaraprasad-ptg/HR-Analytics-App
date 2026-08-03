"""Unit tests for Phase 4a vector search helpers."""

from __future__ import annotations

import pytest

from phase4a.config import VectorSearchConfig
from phase4a.embeddings import truncate_text


def _cfg(**overrides) -> VectorSearchConfig:
    base = dict(
        neo4j_uri="bolt://localhost:7687",
        neo4j_user="neo4j",
        neo4j_password="test",
        aws_region="us-west-2",
        embedding_model_id="amazon.titan-embed-text-v2:0",
        embedding_dimensions=1024,
        index_name="performance_review_embedding",
        embedding_property="embedding",
        batch_size=32,
        max_text_chars=100,
        similarity_function="cosine",
    )
    base.update(overrides)
    return VectorSearchConfig(**base)


def test_truncate_text_short():
    assert truncate_text("hello", 100) == "hello"


def test_truncate_text_long():
    text = "a" * 150
    out = truncate_text(text, 100)
    assert len(out) == 100
    assert out.endswith("…")


def test_load_config_requires_password(monkeypatch):
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    from phase4a.config import load_config

    with pytest.raises(RuntimeError, match="NEO4J_PASSWORD"):
        load_config()


def test_load_config_rejects_bad_dimensions(monkeypatch):
    monkeypatch.setenv("NEO4J_PASSWORD", "x")
    monkeypatch.setenv("BEDROCK_EMBEDDING_DIMENSIONS", "768")
    from phase4a.config import load_config

    with pytest.raises(ValueError, match="256, 512, or 1024"):
        load_config()


def test_search_similar_reviews_empty_query(monkeypatch):
    from phase4a import search as search_mod

    monkeypatch.setattr(search_mod, "is_search_ready", lambda: True)
    assert search_mod.search_similar_reviews("   ", top_k=5) == []


def test_search_similar_reviews_happy_path(monkeypatch):
    from phase4a import search as search_mod

    monkeypatch.setattr(search_mod, "is_search_ready", lambda: True)
    monkeypatch.setattr(search_mod, "load_config", lambda: _cfg())
    monkeypatch.setattr(search_mod, "embed_query", lambda text, cfg=None: [0.1] * 1024)
    monkeypatch.setattr(
        search_mod,
        "run_query",
        lambda cypher, params=None, cfg=None: [
            {
                "review_id": "RV1",
                "employment_id": "E1",
                "overall_rating": 4,
                "review_date": "2025-01-01",
                "review_text": "Great leadership and mentoring skills across the team.",
                "score": 0.91,
            }
        ],
    )

    hits = search_mod.search_similar_reviews("leadership mentoring", top_k=3)
    assert len(hits) == 1
    assert hits[0]["review_id"] == "RV1"
    assert hits[0]["score"] == 0.91
    assert "leadership" in hits[0]["review_text"].lower()


def test_search_not_ready_raises(monkeypatch):
    from phase4a import search as search_mod

    monkeypatch.setattr(search_mod, "is_search_ready", lambda: False)
    monkeypatch.setattr(search_mod, "load_config", lambda: _cfg())
    with pytest.raises(RuntimeError, match="not ready"):
        search_mod.search_similar_reviews("anything")


def test_is_search_ready_requires_online(monkeypatch):
    from phase4a import search as search_mod

    monkeypatch.setattr(
        search_mod,
        "corpus_stats",
        lambda: {"review_count": 10, "embedded_count": 10, "coverage": 1.0},
    )
    monkeypatch.setattr(
        search_mod,
        "index_status",
        lambda: {"exists": True, "state": "POPULATING", "ready": False},
    )
    assert search_mod.is_search_ready() is False

    monkeypatch.setattr(
        search_mod,
        "index_status",
        lambda: {"exists": True, "state": "ONLINE", "ready": True},
    )
    assert search_mod.is_search_ready() is True


def test_is_search_ready_false_without_embeddings(monkeypatch):
    from phase4a import search as search_mod

    monkeypatch.setattr(
        search_mod,
        "corpus_stats",
        lambda: {"review_count": 10, "embedded_count": 0, "coverage": 0.0},
    )
    monkeypatch.setattr(
        search_mod,
        "index_status",
        lambda: {"exists": True, "state": "ONLINE", "ready": True},
    )
    assert search_mod.is_search_ready() is False


def test_phase4b_reexports_run_question():
    from phase4b import run_question
    from phase3.graphrag.pipeline import run_question as canonical

    assert run_question is canonical


def test_reviews_service_uses_phase4a_ready(monkeypatch):
    from phase5.api.reviews import service as reviews_service

    monkeypatch.setattr(reviews_service, "tier2_available", lambda: True)

    import phase4a.search as search_mod

    monkeypatch.setattr(search_mod, "is_search_ready", lambda: True)
    monkeypatch.setattr(
        search_mod,
        "search_similar_reviews",
        lambda query, top_k=5: [
            {"review_id": "RV9", "score": 0.8, "review_text": "ok", "overall_rating": 5}
        ],
    )

    assert reviews_service.reviews_search_available() is True
    result = reviews_service.search_reviews("mentoring")
    assert result["available"] is True
    assert result["results"][0]["review_id"] == "RV9"
