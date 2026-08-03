"""Similarity search over PerformanceReview embeddings (Phase 4a)."""

from __future__ import annotations

import logging
from typing import Any

from phase4a.config import load_config
from phase4a.create_index import index_status
from phase4a.embeddings import embed_query
from phase4a.neo4j_client import run_query

logger = logging.getLogger(__name__)


def corpus_stats() -> dict[str, Any]:
    """Return review / embedding coverage counts."""
    cfg = load_config()
    prop = cfg.embedding_property
    rows = run_query(
        f"""
        MATCH (pr:PerformanceReview)
        RETURN count(pr) AS review_count,
               sum(CASE WHEN pr.{prop} IS NOT NULL THEN 1 ELSE 0 END) AS embedded_count
        """,
        cfg=cfg,
    )
    row = rows[0] if rows else {"review_count": 0, "embedded_count": 0}
    review_count = int(row.get("review_count") or 0)
    embedded_count = int(row.get("embedded_count") or 0)
    return {
        "review_count": review_count,
        "embedded_count": embedded_count,
        "coverage": (embedded_count / review_count) if review_count else 0.0,
    }


def is_search_ready() -> bool:
    """True when reviews have embeddings and the vector index is ONLINE."""
    try:
        stats = corpus_stats()
        if stats["embedded_count"] < 1:
            return False
        idx = index_status()
        return bool(idx.get("exists")) and bool(idx.get("ready"))
    except Exception:  # noqa: BLE001
        logger.debug("is_search_ready check failed", exc_info=True)
        return False


def search_similar_reviews(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    """
    Embed ``query`` with Bedrock and return the top-k similar PerformanceReview nodes.

    Each hit includes: review_id, overall_rating, score, review_text (snippet),
    employment_id, review_date.
    """
    text = (query or "").strip()
    if not text:
        return []

    top_k = max(1, min(int(top_k), 25))
    cfg = load_config()

    if not is_search_ready():
        raise RuntimeError(
            "Vector search is not ready. Load Tier 2 reviews, run "
            "`python -m phase4a.embed_reviews`, and ensure the vector index exists."
        )

    vector = embed_query(text, cfg=cfg)
    rows = run_query(
        """
        CALL db.index.vector.queryNodes($index_name, $top_k, $embedding)
        YIELD node, score
        RETURN node.review_id AS review_id,
               node.employment_id AS employment_id,
               node.overall_rating AS overall_rating,
               node.review_date AS review_date,
               node.review_text AS review_text,
               score
        ORDER BY score DESC
        """,
        {
            "index_name": cfg.index_name,
            "top_k": top_k,
            "embedding": vector,
        },
        cfg=cfg,
    )

    hits: list[dict[str, Any]] = []
    for row in rows:
        snippet = str(row.get("review_text") or "")
        if len(snippet) > 280:
            snippet = snippet[:277].rstrip() + "…"
        hits.append(
            {
                "review_id": row.get("review_id"),
                "employment_id": row.get("employment_id"),
                "overall_rating": row.get("overall_rating"),
                "review_date": row.get("review_date"),
                "review_text": snippet,
                "score": round(float(row.get("score") or 0.0), 6),
            }
        )
    return hits
