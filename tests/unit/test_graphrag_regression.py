"""Tests for GraphRAG question bank and regression scoring."""

from __future__ import annotations

from pathlib import Path

import yaml

from phase3.graphrag.run_regression import _score, run_regression

BANK_PATH = Path(__file__).resolve().parents[2] / "phase3/graphrag/question_bank.yaml"


def test_question_bank_has_discrimination_pairs():
    with open(BANK_PATH, encoding="utf-8") as handle:
        bank = yaml.safe_load(handle)
    assert len(bank["questions"]) == 30
    tiers = {q["tier"] for q in bank["questions"]}
    assert tiers == {1, 2}
    tier1 = [q for q in bank["questions"] if q["tier"] == 1]
    assert len(tier1) == 26
    by_id = {q["id"]: q for q in bank["questions"]}
    assert "Active" in (by_id[1].get("expected_cypher_contains") or [])
    assert "Active" in (by_id[18].get("expected_cypher_contains") or [])
    assert "ASC" in (by_id[19].get("expected_cypher_contains") or [])
    assert "effective_start_date" in (by_id[25].get("expected_cypher_contains") or [])
    assert "REPORTS_TO" in (by_id[26].get("expected_cypher_contains") or [])
    assert "HAS_EMPLOYMENT" in (by_id[27].get("expected_cypher_contains") or [])
    assert "BELONGS_TO" in (by_id[28].get("expected_cypher_contains") or [])
    assert "exception_flag" in (by_id[29].get("expected_cypher_contains") or [])
    assert "Department" in (by_id[30].get("expected_cypher_contains") or [])


def test_score_count_greater_than_zero():
    assert _score("count_greater_than_zero", {"cypher": "MATCH (n) RETURN n", "rows_returned": 1})
    assert not _score("count_greater_than_zero", {"cypher": "MATCH (n) RETURN n", "rows_returned": 0})
    assert not _score("count_greater_than_zero", {"cypher": "", "rows_returned": 5})


def test_score_cypher_contains_and_excludes():
    active_cypher = (
        "MATCH (e:Employee) WHERE e.worker_status = 'Active' RETURN count(e) AS c"
    )
    all_cypher = "MATCH (e:Employee) RETURN count(e) AS employee_count"
    q_active = {
        "expected_cypher_contains": ["worker_status", "Active"],
        "expected_cypher_excludes": [],
    }
    q_all = {
        "expected_cypher_contains": [],
        "expected_cypher_excludes": [
            "worker_status = 'Active'",
            'worker_status = "Active"',
        ],
    }
    assert _score("count_greater_than_zero", {"cypher": active_cypher, "rows_returned": 1}, q_active)
    assert not _score("count_greater_than_zero", {"cypher": all_cypher, "rows_returned": 1}, q_active)
    assert _score("count_greater_than_zero", {"cypher": all_cypher, "rows_returned": 1}, q_all)
    assert not _score("count_greater_than_zero", {"cypher": active_cypher, "rows_returned": 1}, q_all)


def test_score_any_result_accepts_cypher_without_rows():
    assert _score("any_result", {"cypher": "MATCH (n) RETURN n", "rows_returned": 0})
    assert not _score("any_result", {"cypher": "", "rows_returned": 0})


def test_extract_cypher_from_retriever_metadata():
    from types import SimpleNamespace

    from phase3.graphrag.retriever import extract_cypher

    cypher = "MATCH (e:Employee) RETURN count(e) AS c"
    result = SimpleNamespace(
        metadata={"cypher": cypher, "__retriever": "Text2CypherRetriever"},
        items=[],
    )
    assert extract_cypher(result) == cypher
    assert extract_cypher(SimpleNamespace(metadata=None, items=[])) == ""


def test_dry_run_regression_tier1_meets_pass_bar():
    report = run_regression(tier=1, dry_run=True)
    assert report["total"] == 26
    assert report["tier1_pass_bar"] == 20
    assert report["overall_pass"] is True
