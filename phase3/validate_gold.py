"""Post-load Gold graph validation."""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from pathlib import Path

import pandas as pd
import yaml

from hr_common.config import load_gold_config
from hr_common.paths import local_gold_import_root, local_silver_scale_root

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = REPO_ROOT / "phase3" / "docs"


def _load_manifest(cfg) -> dict:
    path = local_gold_import_root(cfg) / "meta" / "export_manifest.json"
    if not path.exists():
        raise FileNotFoundError(f"Export manifest not found: {path}")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _neo4j_driver():
    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("NEO4J_USER", "neo4j")
    password = os.environ.get("NEO4J_PASSWORD", "")
    if not password:
        return None
    from neo4j import GraphDatabase

    return GraphDatabase.driver(uri, auth=(user, password))


def _run_query(driver, cypher: str) -> list:
    with driver.session() as session:
        return [r.data() for r in session.run(cypher)]


def _read_silver_parquet(cfg, table: str) -> pd.DataFrame:
    root = local_silver_scale_root(cfg)
    path = root / table if "/" not in table else root / table.split("/", 1)[0] / table.split("/", 1)[1]
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(str(path))


def validate(cfg_path: str, tier: int = 1, skip_neo4j: bool = False) -> dict:
    cfg = load_gold_config(cfg_path)
    manifest = _load_manifest(cfg)
    results: list[dict] = []
    passed = True

    # Manifest sanity — export completed
    node_total = sum(manifest.get("nodes", {}).values())
    rel_total = sum(manifest.get("relationships", {}).values())
    ok = node_total > 0 and rel_total > 0
    results.append({"check": "manifest_nonempty", "ok": ok, "nodes": node_total, "relationships": rel_total})
    passed = passed and ok

    pay_element_count = manifest.get("nodes", {}).get("PayElement", 0)
    ok = pay_element_count <= 50
    results.append({"check": "pay_element_catalog_size", "ok": ok, "count": pay_element_count})
    passed = passed and ok

    driver = None if skip_neo4j else _neo4j_driver()
    if driver is None:
        results.append({
            "check": "neo4j_connectivity",
            "ok": True,
            "skipped": True,
            "reason": "NEO4J_PASSWORD not set — graph checks skipped",
        })
    else:
        try:
            node_tiers = {n["label"]: n["tier"] for n in yaml.safe_load(
                open(REPO_ROOT / "phase3" / "mapping" / "node_mappings.yaml", encoding="utf-8")
            )["nodes"]}
            for label, expected in manifest.get("nodes", {}).items():
                if node_tiers.get(label, 99) > tier:
                    continue
                rows = _run_query(driver, f"MATCH (n:{label}) RETURN count(n) AS c")
                actual = rows[0]["c"] if rows else -1
                ok = actual == expected
                results.append({"check": f"node_count:{label}", "ok": ok, "expected": expected, "actual": actual})
                passed = passed and ok

            orphan_checks = [
                ("orphan_assignment", "MATCH (a:Assignment) WHERE NOT (a)-[:FOR_POSITION]->() RETURN count(a) AS c"),
                ("orphan_payroll_summary", (
                    "MATCH (p:PayrollSummary) WHERE NOT (p)-[:FOR_PERIOD]->() "
                    "OR NOT ()-[:HAS_PAYROLL_SUMMARY]->(p) RETURN count(p) AS c"
                )),
            ]
            for name, cypher in orphan_checks:
                c = _run_query(driver, cypher)[0]["c"]
                ok = c == 0
                results.append({"check": name, "ok": ok, "count": c})
                passed = passed and ok

            self_report = _run_query(
                driver,
                "MATCH (a:Assignment)-[r:REPORTS_TO]->(e:Employee) "
                "WHERE a.employment_id = e.employment_id RETURN count(r) AS c",
            )[0]["c"]
            ok = self_report == 0
            results.append({"check": "reports_to_self", "ok": ok, "count": self_report})
            passed = passed and ok

            # Spec § Phase 3: ≥8 multi-hop ontology validation queries
            multi_hop = [
                (
                    "multihop_vacancy_by_department",
                    """
                    MATCH (pos:Position {status: 'vacant'})-[:BELONGS_TO]->(d:Department)
                    RETURN d.name AS department_name, count(pos) AS vacant_count
                    ORDER BY vacant_count DESC LIMIT 5
                    """,
                ),
                (
                    "multihop_span_of_control",
                    """
                    MATCH (mgr:Employee)<-[:REPORTS_TO]-(a:Assignment {is_current: true})
                    WITH mgr, count(a) AS direct_reports
                    WHERE direct_reports > 5
                    RETURN mgr.employment_id AS manager_id, direct_reports
                    ORDER BY direct_reports DESC LIMIT 10
                    """,
                ),
                (
                    "multihop_salary_by_grade",
                    """
                    MATCH (e:Employee)-[:HAS_COMPENSATION]->(cr:CompensationRecord)
                    MATCH (e)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
                          -[:FOR_POSITION]->(pos:Position)-[:GRADED_AT]->(g:Grade)
                    RETURN g.name AS grade_name, round(avg(cr.base_salary), 2) AS avg_salary,
                           count(DISTINCT e) AS employees
                    ORDER BY grade_name LIMIT 20
                    """,
                ),
                (
                    "multihop_ot_by_department",
                    """
                    MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
                          -[:FOR_POSITION]->(pos:Position)-[:BELONGS_TO]->(d:Department)
                    MATCH (e)-[:HAS_TIMECARD]->(tc:TimecardSummary)
                    RETURN d.name AS department_name, round(sum(tc.overtime_hours), 2) AS total_ot
                    ORDER BY total_ot DESC LIMIT 10
                    """,
                ),
                (
                    "multihop_headcount_by_job_family",
                    """
                    MATCH (jf:JobFamily)-[:HAS_PROFILE]->(jp:JobProfile)
                          <-[:CLASSIFIED_AS]-(pos:Position)
                          <-[:FOR_POSITION]-(a:Assignment {is_current: true})
                          <-[:HAS_ASSIGNMENT]-(e:Employee)
                    WHERE e.worker_status = 'Active'
                    RETURN jf.name AS job_family, count(DISTINCT e) AS active_employees
                    ORDER BY active_employees DESC LIMIT 10
                    """,
                ),
                (
                    "multihop_org_hierarchy",
                    """
                    MATCH (le:LegalEntity)-[:HAS_DIVISION]->(div:Division)
                          -[:HAS_DEPARTMENT]->(d:Department)
                    RETURN le.name AS legal_entity, div.name AS division,
                           count(d) AS departments
                    ORDER BY departments DESC LIMIT 10
                    """,
                ),
                (
                    "multihop_payroll_by_paygroup",
                    """
                    MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
                    RETURN pp.paygroup_id AS paygroup_id,
                           round(sum(ps.gross_pay), 2) AS total_gross,
                           count(ps) AS rows
                    ORDER BY total_gross DESC LIMIT 10
                    """,
                ),
                (
                    "multihop_management_titles",
                    """
                    MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
                          -[:FOR_POSITION]->(pos:Position)-[:CLASSIFIED_AS]->(jp:JobProfile)
                          <-[:HAS_PROFILE]-(jf:JobFamily)
                    WHERE toLower(jp.title) CONTAINS 'manager'
                       OR toLower(jp.title) CONTAINS 'director'
                    RETURN jf.name AS job_family, count(DISTINCT e) AS management_count
                    ORDER BY management_count DESC LIMIT 10
                    """,
                ),
            ]
            for name, cypher in multi_hop:
                rows = _run_query(driver, cypher)
                ok = len(rows) > 0
                results.append({
                    "check": name,
                    "ok": ok,
                    "rows": len(rows),
                })
                passed = passed and ok

            if tier >= 2:
                t2 = _run_query(driver, "MATCH (pr:PerformanceReview) RETURN count(pr) AS c")
                c = t2[0]["c"] if t2 else 0
                ok = c > 0
                results.append({"check": "tier2_performance_review_present", "ok": ok, "count": c})
                passed = passed and ok

            # Reconciliation sample
            ps = _read_silver_parquet(cfg, "payroll_summary")
            if not ps.empty and "pay_period_id" in ps.columns:
                sample_periods = random.sample(list(ps["pay_period_id"].unique()), min(3, ps["pay_period_id"].nunique()))
                for pp in sample_periods:
                    silver_sum = float(ps.loc[ps["pay_period_id"] == pp, "gross_pay"].sum())
                    with driver.session() as session:
                        rec = session.run(
                            "MATCH (p:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod {pay_period_id: $pp}) "
                            "RETURN sum(p.gross_pay) AS s",
                            pp=pp,
                        ).single()
                        graph_sum = float(rec["s"] or 0)
                    ok = abs(silver_sum - graph_sum) < 0.01
                    results.append({
                        "check": f"reconcile_payroll_gross:{pp}",
                        "ok": ok,
                        "silver": silver_sum,
                        "graph": graph_sum,
                    })
                    passed = passed and ok

        finally:
            driver.close()

    report = {"scale": cfg.scale, "tier": tier, "passed": passed, "checks": results}
    out_dir = Path("data/gold") / f"scale={cfg.scale}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "validation_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    md_lines = [
        f"# Gold Validation Report — {cfg.scale}",
        "",
        f"- **Tier:** {tier}",
        f"- **Status:** {'passed' if passed else 'failed'}",
        "",
        f"Report: `{out_path}`",
    ]
    (DOCS_DIR / "gold_validation_report.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Gold Neo4j graph")
    parser.add_argument("--config", default="phase2/config/pilot.yaml")
    parser.add_argument("--scale", default=None, help="Deprecated — use --config")
    parser.add_argument("--tier", type=int, default=1)
    parser.add_argument("--skip-neo4j", action="store_true")
    args = parser.parse_args(argv)

    report = validate(args.config, tier=args.tier, skip_neo4j=args.skip_neo4j)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
