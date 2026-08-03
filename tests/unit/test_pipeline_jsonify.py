"""Unit tests for GraphRAG date jsonify helpers."""

from __future__ import annotations

from types import SimpleNamespace

from phase3.graphrag.pipeline import _format_long_date, _jsonify


def test_format_long_date():
    assert _format_long_date(2025, 6, 16) == "June 16, 2025"


def test_jsonify_neo4j_like_date():
    value = SimpleNamespace(year=2025, month=6, day=16, iso_format=lambda: "2025-06-16")
    assert _jsonify({"hire_date": value}) == {"hire_date": "June 16, 2025"}


def test_jsonify_passthrough_primitives():
    assert _jsonify({"n": 3, "s": "ok"}) == {"n": 3, "s": "ok"}
