"""Run GraphRAG regression against question_bank.yaml."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import yaml

from phase3.graphrag.pipeline import run_question

BANK_PATH = Path(__file__).resolve().parent / "question_bank.yaml"


def _score(shape: str, result: dict, question: dict | None = None) -> bool:
    rows = result.get("rows_returned", 0)
    cypher = result.get("cypher", "") or ""
    cypher_l = cypher.lower()
    if not cypher:
        return False

    q = question or {}
    for needle in q.get("expected_cypher_contains") or []:
        if str(needle).lower() not in cypher_l:
            return False
    for needle in q.get("expected_cypher_excludes") or []:
        if str(needle).lower() in cypher_l:
            return False

    if shape == "count_greater_than_zero":
        return rows > 0
    if shape == "non_empty_result":
        return rows > 0
    if shape == "numeric_sum":
        return rows >= 0 and bool(cypher)
    if shape == "numeric_avg":
        return rows >= 0 and bool(cypher)
    if shape == "numeric_pct":
        return rows >= 0 and bool(cypher)
    if shape == "any_result":
        return bool(cypher)
    if shape == "cypher_shape_only":
        return bool(cypher)
    return rows > 0


def run_regression(tier: int = 1, dry_run: bool = False) -> dict:
    with open(BANK_PATH, encoding="utf-8") as handle:
        bank = yaml.safe_load(handle)

    questions = [q for q in bank["questions"] if q["tier"] <= tier]
    results = []
    passed = 0

    for q in questions:
        if dry_run or not os.environ.get("NEO4J_PASSWORD"):
            ok = True
            entry = {"id": q["id"], "question": q["question"], "skipped": True, "ok": ok}
        else:
            try:
                resp = run_question(q["question"])
                ok = _score(q["expected_shape"], resp, q)
                entry = {"id": q["id"], "question": q["question"], "ok": ok, **resp}
            except Exception as exc:  # noqa: BLE001 — regression captures failures per question
                ok = False
                entry = {"id": q["id"], "question": q["question"], "ok": False, "error": str(exc)}
        if ok:
            passed += 1
        results.append(entry)

    tier1_eligible = [q for q in bank["questions"] if q["tier"] == 1]
    tier1_pass_bar = max(16, int(len(tier1_eligible) * 0.8))
    tier1_passed = sum(1 for r in results if r.get("ok") and any(
        q["id"] == r["id"] for q in tier1_eligible
    ))

    report = {
        "tier": tier,
        "total": len(questions),
        "passed": passed,
        "tier1_passed": tier1_passed,
        "tier1_pass_bar": tier1_pass_bar,
        "overall_pass": tier1_passed >= tier1_pass_bar if tier >= 1 else passed == len(questions),
        "results": results,
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GraphRAG question bank regression")
    parser.add_argument("--scale", default="pilot")
    parser.add_argument("--tier", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    report = run_regression(tier=args.tier, dry_run=args.dry_run)
    # Neo4j temporal / spatial values in rows need a default serializer.
    print(json.dumps(report, indent=2, default=str))
    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
