"""Load Tier 2 PerformanceReview nodes (+ REVIEWED_IN) from Silver into Neo4j."""

from __future__ import annotations

import argparse
import logging
from typing import Any

import pandas as pd

from hr_common.config import load_gold_config
from phase3.export.export_io import read_silver_table, strip_columns
from phase4a.config import load_config
from phase4a.neo4j_client import get_driver

logger = logging.getLogger(__name__)

_REVIEW_PROPS = ["review_id", "employment_id", "review_date", "overall_rating", "review_text"]


def _batches(rows: list[dict[str, Any]], size: int):
    for i in range(0, len(rows), size):
        yield rows[i : i + size]


def load_performance_reviews_from_silver(
    *,
    config_path: str = "phase2/config/pilot.yaml",
    batch_size: int = 500,
    limit: int | None = None,
) -> dict[str, int]:
    """MERGE PerformanceReview nodes and REVIEWED_IN edges from Silver Parquet."""
    gold_cfg = load_gold_config(config_path)
    df = read_silver_table(gold_cfg, "dimensions/performance_review")
    if df.empty:
        raise RuntimeError(
            f"No performance_review rows in Silver for scale={gold_cfg.scale}. "
            "Run Phase 2 dimensions first."
        )

    df = strip_columns(df, ["processed_at", "pipeline_version"])
    missing = [c for c in _REVIEW_PROPS if c not in df.columns]
    if missing:
        raise RuntimeError(f"performance_review missing columns: {missing}")

    df = df[_REVIEW_PROPS].dropna(subset=["review_id", "employment_id", "review_text"])
    df = df.drop_duplicates(subset=["review_id"])
    if limit is not None:
        df = df.head(limit)

    # Normalize types for Neo4j
    df = df.copy()
    df["review_id"] = df["review_id"].astype(str)
    df["employment_id"] = df["employment_id"].astype(str)
    df["review_text"] = df["review_text"].astype(str)
    df["overall_rating"] = pd.to_numeric(df["overall_rating"], errors="coerce")
    df["review_date"] = df["review_date"].astype(str)

    rows = df.to_dict(orient="records")
    cfg = load_config()
    driver = get_driver(cfg)

    merged_nodes = 0
    merged_rels = 0
    try:
        with driver.session() as session:
            session.run(
                "CREATE CONSTRAINT review_id_performancereview IF NOT EXISTS "
                "FOR (n:PerformanceReview) REQUIRE n.review_id IS UNIQUE"
            )
            for batch in _batches(rows, batch_size):
                result = session.run(
                    """
                    UNWIND $rows AS row
                    MERGE (pr:PerformanceReview {review_id: row.review_id})
                    SET pr.employment_id = row.employment_id,
                        pr.review_date = row.review_date,
                        pr.overall_rating = row.overall_rating,
                        pr.review_text = row.review_text
                    WITH pr, row
                    OPTIONAL MATCH (e:Employee {employment_id: row.employment_id})
                    FOREACH (_ IN CASE WHEN e IS NULL THEN [] ELSE [1] END |
                      MERGE (e)-[:REVIEWED_IN]->(pr)
                    )
                    RETURN count(pr) AS nodes
                    """,
                    {"rows": batch},
                )
                record = result.single()
                merged_nodes += int(record["nodes"]) if record else 0
                merged_rels += len(batch)
    finally:
        driver.close()

    logger.info(
        "Loaded %s PerformanceReview nodes from Silver (scale=%s)",
        len(rows),
        gold_cfg.scale,
    )
    return {
        "scale": gold_cfg.scale,
        "reviews_loaded": len(rows),
        "nodes_merged": merged_nodes,
        "rel_attempts": merged_rels,
    }


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(
        description="Load PerformanceReview nodes from Silver into Neo4j (Tier 2)"
    )
    parser.add_argument("--config", default="phase2/config/pilot.yaml")
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--limit", type=int, default=None, help="Optional cap for smoke tests")
    args = parser.parse_args(argv)

    summary = load_performance_reviews_from_silver(
        config_path=args.config,
        batch_size=args.batch_size,
        limit=args.limit,
    )
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
