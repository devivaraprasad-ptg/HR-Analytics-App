"""Neo4j driver helpers for Phase 4a."""

from __future__ import annotations

from typing import Any

from neo4j import Driver, GraphDatabase

from phase4a.config import VectorSearchConfig, load_config


def get_driver(cfg: VectorSearchConfig | None = None) -> Driver:
    cfg = cfg or load_config()
    return GraphDatabase.driver(cfg.neo4j_uri, auth=(cfg.neo4j_user, cfg.neo4j_password))


def run_write(cypher: str, params: dict[str, Any] | None = None, *, cfg: VectorSearchConfig | None = None) -> None:
    driver = get_driver(cfg)
    try:
        with driver.session() as session:
            session.run(cypher, params or {})
    finally:
        driver.close()


def run_query(
    cypher: str,
    params: dict[str, Any] | None = None,
    *,
    cfg: VectorSearchConfig | None = None,
) -> list[dict[str, Any]]:
    driver = get_driver(cfg)
    try:
        with driver.session() as session:
            result = session.run(cypher, params or {})
            return [record.data() for record in result]
    finally:
        driver.close()
