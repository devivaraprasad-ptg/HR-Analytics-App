"""Unit tests for GraphRAG Cypher LRU cache."""

from __future__ import annotations

from phase3.graphrag.cypher_cache import CypherCache, normalize_cache_key
from phase3.graphrag import pipeline as graphrag_pipeline


def test_normalize_cache_key_collapses_whitespace():
    assert normalize_cache_key("  How  Many   Employees? ") == "how many employees?"


def test_cypher_cache_lru_get_put():
    cache = CypherCache(max_size=2)
    cache.put("Q1", "MATCH (e:Employee) RETURN count(e)")
    cache.put("Q2", "MATCH (d:Department) RETURN count(d)")
    assert cache.get("q1") is not None
    cache.put("Q3", "MATCH (p:Person) RETURN count(p)")
    assert cache.get("Q2") is None  # evicted
    assert cache.get("Q1") is not None
    assert cache.get("Q3") is not None


def test_run_question_reuses_cached_cypher(monkeypatch):
    graphrag_pipeline.cypher_cache.clear()
    calls = {"retrieve": 0}

    def fake_retrieve(question: str):
        calls["retrieve"] += 1
        return {
            "cypher": (
                "MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true}) "
                "WHERE e.worker_status = 'Active' RETURN count(DISTINCT e) AS headcount"
            )
        }

    monkeypatch.setattr(graphrag_pipeline, "retrieve_cypher", fake_retrieve)
    monkeypatch.setattr(graphrag_pipeline, "validate_cypher", lambda c, allowed=None: (True, []))
    monkeypatch.setattr(
        graphrag_pipeline,
        "check_question_cypher_fidelity",
        lambda q, c: (True, []),
    )
    monkeypatch.setattr(graphrag_pipeline, "_execute_cypher", lambda c, params=None: [{"headcount": 10}])
    monkeypatch.setattr(graphrag_pipeline, "_synthesize_answer", lambda *a, **k: "There are 10 people.")

    q = "What is the active headcount?"
    first = graphrag_pipeline.run_question(q)
    second = graphrag_pipeline.run_question(q)
    assert first["cypher"]
    assert second["cypher"] == first["cypher"]
    assert calls["retrieve"] == 1
