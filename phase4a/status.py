"""Phase 4a readiness / status CLI."""

from __future__ import annotations

import argparse
import json
import logging

from phase4a.config import load_config
from phase4a.create_index import index_status
from phase4a.search import corpus_stats, is_search_ready


def status_report() -> dict:
    cfg = load_config()
    stats = corpus_stats()
    idx = index_status()
    return {
        "ready": is_search_ready(),
        "neo4j_uri": cfg.neo4j_uri,
        "embedding_model_id": cfg.embedding_model_id,
        "embedding_dimensions": cfg.embedding_dimensions,
        "index": idx,
        "corpus": stats,
    }


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Phase 4a vector search status")
    parser.parse_args(argv)
    report = status_report()
    print(json.dumps(report, indent=2))
    return 0 if report.get("ready") else 1


if __name__ == "__main__":
    raise SystemExit(main())
