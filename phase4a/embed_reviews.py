"""Batch-embed PerformanceReview.review_text via Bedrock and store on Neo4j nodes."""

from __future__ import annotations

import argparse
import logging
import time
from typing import Any

from phase4a.config import VectorSearchConfig, load_config
from phase4a.create_index import create_vector_index
from phase4a.embeddings import embed_texts
from phase4a.neo4j_client import get_driver

logger = logging.getLogger(__name__)


def _fetch_pending_reviews(
    cfg: VectorSearchConfig,
    *,
    limit: int | None,
    force: bool,
) -> list[dict[str, Any]]:
    prop = cfg.embedding_property
    where = "pr.review_text IS NOT NULL AND trim(pr.review_text) <> ''"
    if not force:
        where += f" AND pr.{prop} IS NULL"

    cypher = f"""
    MATCH (pr:PerformanceReview)
    WHERE {where}
    RETURN pr.review_id AS review_id, pr.review_text AS review_text
    ORDER BY pr.review_id
    """
    if limit is not None:
        cypher += f"\nLIMIT {int(limit)}"

    driver = get_driver(cfg)
    try:
        with driver.session() as session:
            return [r.data() for r in session.run(cypher)]
    finally:
        driver.close()


def _write_embeddings(
    cfg: VectorSearchConfig,
    rows: list[dict[str, Any]],
) -> int:
    if not rows:
        return 0
    prop = cfg.embedding_property
    cypher = f"""
    UNWIND $rows AS row
    MATCH (pr:PerformanceReview {{review_id: row.review_id}})
    SET pr.{prop} = row.embedding,
        pr.embedding_model = row.model_id,
        pr.embedding_dims = row.dims,
        pr.embedded_at = datetime()
    RETURN count(pr) AS updated
    """
    driver = get_driver(cfg)
    try:
        with driver.session() as session:
            result = session.run(cypher, {"rows": rows})
            record = result.single()
            return int(record["updated"]) if record else 0
    finally:
        driver.close()


def embed_pending_reviews(
    *,
    limit: int | None = None,
    force: bool = False,
    create_index: bool = True,
) -> dict[str, Any]:
    """Embed reviews missing vectors (or all if force=True)."""
    cfg = load_config()
    pending = _fetch_pending_reviews(cfg, limit=limit, force=force)
    if not pending:
        status = {
            "embedded": 0,
            "skipped": 0,
            "reason": "No pending reviews (load Tier 2 reviews first if count is zero)",
            "model_id": cfg.embedding_model_id,
            "dimensions": cfg.embedding_dimensions,
        }
        if create_index:
            status["index"] = create_vector_index()
        return status

    t0 = time.perf_counter()
    updated = 0
    errors = 0
    batch_size = cfg.batch_size

    for i in range(0, len(pending), batch_size):
        chunk = pending[i : i + batch_size]
        texts = [str(row["review_text"]) for row in chunk]
        try:
            vectors = embed_texts(texts, cfg=cfg)
        except Exception:  # noqa: BLE001
            logger.exception("Batch embed failed at offset %s", i)
            errors += len(chunk)
            continue

        payload = [
            {
                "review_id": chunk[j]["review_id"],
                "embedding": vectors[j],
                "model_id": cfg.embedding_model_id,
                "dims": cfg.embedding_dimensions,
            }
            for j in range(len(chunk))
        ]
        updated += _write_embeddings(cfg, payload)
        logger.info(
            "Embedded %s/%s reviews",
            min(i + batch_size, len(pending)),
            len(pending),
        )

    result: dict[str, Any] = {
        "embedded": updated,
        "pending_seen": len(pending),
        "errors": errors,
        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
        "model_id": cfg.embedding_model_id,
        "dimensions": cfg.embedding_dimensions,
    }
    if create_index:
        result["index"] = create_vector_index()
    return result


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Embed PerformanceReview texts (Phase 4a)")
    parser.add_argument("--limit", type=int, default=None, help="Max reviews to embed this run")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-embed reviews that already have embeddings",
    )
    parser.add_argument(
        "--skip-index",
        action="store_true",
        help="Do not create/refresh the vector index after embedding",
    )
    args = parser.parse_args(argv)

    summary = embed_pending_reviews(
        limit=args.limit,
        force=args.force,
        create_index=not args.skip_index,
    )
    print(summary)
    return 0 if summary.get("errors", 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
