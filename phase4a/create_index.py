"""Create / verify the Neo4j vector index for PerformanceReview embeddings."""

from __future__ import annotations

import argparse
import logging

from phase4a.config import load_config
from phase4a.neo4j_client import run_query, run_write

logger = logging.getLogger(__name__)


def create_vector_index(*, force_dimensions: int | None = None) -> dict:
    """Create the vector index if missing. Returns status dict."""
    cfg = load_config()
    dims = force_dimensions or cfg.embedding_dimensions
    if dims not in {256, 512, 1024}:
        raise ValueError(f"Unsupported vector dimensions: {dims}")

    cypher = f"""
    CREATE VECTOR INDEX {cfg.index_name} IF NOT EXISTS
    FOR (n:PerformanceReview)
    ON (n.{cfg.embedding_property})
    OPTIONS {{
      indexConfig: {{
        `vector.dimensions`: {dims},
        `vector.similarity_function`: '{cfg.similarity_function}'
      }}
    }}
    """
    run_write(cypher, cfg=cfg)
    return index_status()


def index_status() -> dict:
    cfg = load_config()
    rows = run_query(
        """
        SHOW INDEXES
        YIELD name, type, state, labelsOrTypes, properties, options
        WHERE name = $name
        RETURN name, type, state, labelsOrTypes, properties, options
        """,
        {"name": cfg.index_name},
        cfg=cfg,
    )
    if not rows:
        return {
            "index_name": cfg.index_name,
            "exists": False,
            "state": None,
            "ready": False,
        }
    row = rows[0]
    state = str(row.get("state") or "")
    return {
        "index_name": cfg.index_name,
        "exists": True,
        "state": state,
        "ready": state.upper() == "ONLINE",
        "type": row.get("type"),
        "labels": row.get("labelsOrTypes"),
        "properties": row.get("properties"),
    }


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Create Neo4j vector index for Phase 4a")
    parser.add_argument("--dimensions", type=int, default=None)
    args = parser.parse_args(argv)

    status = create_vector_index(force_dimensions=args.dimensions)
    logger.info("Vector index status: %s", status)
    return 0 if status.get("exists") else 1


if __name__ == "__main__":
    raise SystemExit(main())
