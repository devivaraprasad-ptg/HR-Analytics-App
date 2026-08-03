"""One-shot Phase 4a setup: load reviews → embed → index → optional smoke search."""

from __future__ import annotations

import argparse
import json
import logging

from phase4a.create_index import create_vector_index
from phase4a.embed_reviews import embed_pending_reviews
from phase4a.load_tier2 import load_tier2_from_silver
from phase4a.search import is_search_ready, search_similar_reviews
from phase4a.status import status_report

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Run Phase 4a vector search setup")
    parser.add_argument("--config", default="phase2/config/pilot.yaml")
    parser.add_argument("--skip-load", action="store_true", help="Skip Silver → Neo4j Tier 2 load")
    parser.add_argument("--skip-embed", action="store_true", help="Skip Bedrock embedding")
    parser.add_argument("--limit", type=int, default=None, help="Limit reviews for smoke runs")
    parser.add_argument("--force-embed", action="store_true")
    parser.add_argument(
        "--smoke-query",
        default="",
        help="Optional natural-language query to exercise search after setup",
    )
    args = parser.parse_args(argv)

    report: dict = {}

    if not args.skip_load:
        report["load"] = load_tier2_from_silver(
            config_path=args.config,
            review_limit=args.limit,
        )

    if not args.skip_embed:
        report["embed"] = embed_pending_reviews(
            limit=args.limit,
            force=args.force_embed,
            create_index=True,
        )
    else:
        report["index"] = create_vector_index()

    report["status"] = status_report()

    if args.smoke_query.strip():
        if not is_search_ready():
            logger.error("Search not ready; skipping smoke query")
            report["smoke"] = {"ok": False, "error": "not_ready"}
        else:
            hits = search_similar_reviews(args.smoke_query.strip(), top_k=3)
            report["smoke"] = {"ok": True, "hits": hits}

    print(json.dumps(report, indent=2, default=str))
    return 0 if report.get("status", {}).get("ready") else 1


if __name__ == "__main__":
    raise SystemExit(main())
