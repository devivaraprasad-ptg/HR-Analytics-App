"""Vector review search — Phase 4a (Bedrock embeddings + Neo4j vector index)."""

from __future__ import annotations

import logging
from typing import Any

from phase5.api.metrics.service import tier2_available

logger = logging.getLogger(__name__)


def reviews_search_available() -> bool:
    """True when Tier 2 reviews exist and Phase 4a vector search is ready."""
    if not tier2_available():
        return False
    try:
        from phase4a.search import is_search_ready

        return bool(is_search_ready())
    except ImportError:
        return False
    except Exception:  # noqa: BLE001
        logger.debug("reviews_search_available check failed", exc_info=True)
        return False


def search_reviews(query: str, top_k: int = 5) -> dict[str, Any]:
    if not query.strip():
        return {"available": reviews_search_available(), "results": [], "error": "Empty query"}

    if not reviews_search_available():
        return {
            "available": False,
            "results": [],
            "reason": (
                "Vector search is not available yet. "
                "Load Tier 2 PerformanceReview nodes, then run: "
                "python -m phase4a.run_embed"
            ),
        }

    try:
        from phase4a.search import search_similar_reviews

        hits = search_similar_reviews(query, top_k=top_k)
        return {"available": True, "results": hits, "query": query, "top_k": top_k}
    except Exception as exc:  # noqa: BLE001
        logger.exception("Review search failed")
        return {"available": True, "results": [], "error": str(exc), "query": query}
