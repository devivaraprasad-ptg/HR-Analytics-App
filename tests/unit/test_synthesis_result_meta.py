"""Synthesis metadata must reflect the full result set, not only the preview."""

from __future__ import annotations

from phase3.graphrag.pipeline import _synthesis_result_meta


def test_synthesis_result_meta_uses_full_title_distribution():
    rows = [{"employment_id": f"E{i}", "job_title": "Junior Lead"} for i in range(40)]
    rows += [{"employment_id": f"E{i}", "job_title": "Senior Engineer"} for i in range(40, 326)]
    meta = _synthesis_result_meta(rows, preview_limit=40)
    assert meta["total_rows"] == 326
    assert meta["preview_rows"] == 40
    assert meta["truncated"] is True
    assert meta["distinct_titles"] == 2
    assert "all_share_title" not in meta
    assert meta["title_counts_top"][0]["title"] == "Senior Engineer"
    assert meta["title_counts_top"][0]["count"] == 286


def test_synthesis_result_meta_all_share_title():
    rows = [{"employment_id": "E1", "job_title": "Analyst"} for _ in range(5)]
    meta = _synthesis_result_meta(rows, preview_limit=40)
    assert meta["all_share_title"] == "Analyst"
    assert meta["truncated"] is False
