"""Load full Tier 2 ontology (reviews, skills, goals, benefits) from Silver into Neo4j."""

from __future__ import annotations

import argparse
import logging
from typing import Any

import pandas as pd

from hr_common.config import load_gold_config
from phase3.export.export_io import read_silver_table, strip_columns
from phase4a.config import load_config
from phase4a.load_reviews import load_performance_reviews_from_silver
from phase4a.neo4j_client import get_driver

logger = logging.getLogger(__name__)

_STRIP = ["processed_at", "pipeline_version"]


def _batches(rows: list[dict[str, Any]], size: int):
    for i in range(0, len(rows), size):
        yield rows[i : i + size]


def _prep_df(df: pd.DataFrame, id_field: str, props: list[str]) -> list[dict[str, Any]]:
    if df.empty:
        return []
    df = strip_columns(df, _STRIP)
    cols = [c for c in props if c in df.columns]
    if id_field not in cols:
        return []
    out = df[cols].dropna(subset=[id_field]).drop_duplicates(subset=[id_field]).copy()
    for col in out.columns:
        if col in {"overall_rating", "proficiency"}:
            out[col] = pd.to_numeric(out[col], errors="coerce")
        else:
            out[col] = out[col].astype(str)
    return out.to_dict(orient="records")


def _ensure_constraints(session) -> None:
    statements = [
        "CREATE CONSTRAINT review_id_performancereview IF NOT EXISTS FOR (n:PerformanceReview) REQUIRE n.review_id IS UNIQUE",
        "CREATE CONSTRAINT goal_id_goal IF NOT EXISTS FOR (n:Goal) REQUIRE n.goal_id IS UNIQUE",
        "CREATE CONSTRAINT skill_id_skill IF NOT EXISTS FOR (n:Skill) REQUIRE n.skill_id IS UNIQUE",
        "CREATE CONSTRAINT plan_id_benefitplan IF NOT EXISTS FOR (n:BenefitPlan) REQUIRE n.plan_id IS UNIQUE",
        "CREATE CONSTRAINT enrollment_id_benefitenrollment IF NOT EXISTS FOR (n:BenefitEnrollment) REQUIRE n.enrollment_id IS UNIQUE",
    ]
    for stmt in statements:
        session.run(stmt)


def _merge_simple_nodes(
    session,
    *,
    label: str,
    id_field: str,
    rows: list[dict[str, Any]],
    set_props: list[str],
    batch_size: int,
) -> int:
    if not rows:
        return 0
    set_clause = ", ".join(f"n.{p} = row.{p}" for p in set_props if p != id_field)
    cypher = f"""
    UNWIND $rows AS row
    MERGE (n:{label} {{{id_field}: row.{id_field}}})
    SET {set_clause}
    RETURN count(n) AS c
    """
    total = 0
    for batch in _batches(rows, batch_size):
        record = session.run(cypher, {"rows": batch}).single()
        total += int(record["c"]) if record else 0
    return total


def load_tier2_from_silver(
    *,
    config_path: str = "phase2/config/pilot.yaml",
    batch_size: int = 500,
    review_limit: int | None = None,
) -> dict[str, Any]:
    """MERGE Tier 2 nodes/relationships from Silver (pilot-friendly incremental load)."""
    gold_cfg = load_gold_config(config_path)
    cfg = load_config()
    driver = get_driver(cfg)

    skills = _prep_df(
        read_silver_table(gold_cfg, "dimensions/skill"),
        "skill_id",
        ["skill_id", "skill_name", "category"],
    )
    goals = _prep_df(
        read_silver_table(gold_cfg, "dimensions/goal"),
        "goal_id",
        ["goal_id", "employment_id", "description", "status"],
    )
    plans = _prep_df(
        read_silver_table(gold_cfg, "dimensions/benefit_plan"),
        "plan_id",
        ["plan_id", "plan_name", "plan_type"],
    )
    enrollments = _prep_df(
        read_silver_table(gold_cfg, "dimensions/benefit_enrollment"),
        "enrollment_id",
        ["enrollment_id", "employment_id", "plan_id", "effective_date", "coverage_tier"],
    )
    emp_skills_df = read_silver_table(gold_cfg, "dimensions/employee_skill")
    emp_skills: list[dict[str, Any]] = []
    if not emp_skills_df.empty:
        emp_skills_df = strip_columns(emp_skills_df, _STRIP)
        need = ["employment_id", "skill_id", "proficiency"]
        if all(c in emp_skills_df.columns for c in need):
            tmp = emp_skills_df[need].dropna(subset=["employment_id", "skill_id"]).copy()
            tmp["employment_id"] = tmp["employment_id"].astype(str)
            tmp["skill_id"] = tmp["skill_id"].astype(str)
            tmp["proficiency"] = pd.to_numeric(tmp["proficiency"], errors="coerce")
            emp_skills = tmp.to_dict(orient="records")

    counts: dict[str, Any] = {"scale": gold_cfg.scale}

    try:
        with driver.session() as session:
            _ensure_constraints(session)
            counts["Skill"] = _merge_simple_nodes(
                session,
                label="Skill",
                id_field="skill_id",
                rows=skills,
                set_props=["skill_id", "skill_name", "category"],
                batch_size=batch_size,
            )
            counts["BenefitPlan"] = _merge_simple_nodes(
                session,
                label="BenefitPlan",
                id_field="plan_id",
                rows=plans,
                set_props=["plan_id", "plan_name", "plan_type"],
                batch_size=batch_size,
            )
            counts["Goal"] = _merge_simple_nodes(
                session,
                label="Goal",
                id_field="goal_id",
                rows=goals,
                set_props=["goal_id", "employment_id", "description", "status"],
                batch_size=batch_size,
            )
            counts["BenefitEnrollment"] = _merge_simple_nodes(
                session,
                label="BenefitEnrollment",
                id_field="enrollment_id",
                rows=enrollments,
                set_props=[
                    "enrollment_id",
                    "employment_id",
                    "plan_id",
                    "effective_date",
                    "coverage_tier",
                ],
                batch_size=batch_size,
            )

            # Relationships
            has_goal = 0
            for batch in _batches(goals, batch_size):
                result = session.run(
                    """
                    UNWIND $rows AS row
                    MATCH (g:Goal {goal_id: row.goal_id})
                    OPTIONAL MATCH (e:Employee {employment_id: row.employment_id})
                    FOREACH (_ IN CASE WHEN e IS NULL THEN [] ELSE [1] END |
                      MERGE (e)-[:HAS_GOAL]->(g)
                    )
                    RETURN count(*) AS c
                    """,
                    {"rows": batch},
                )
                record = result.single()
                has_goal += int(record["c"]) if record else 0
            counts["HAS_GOAL"] = has_goal

            has_skill = 0
            for batch in _batches(emp_skills, batch_size):
                result = session.run(
                    """
                    UNWIND $rows AS row
                    MATCH (s:Skill {skill_id: row.skill_id})
                    OPTIONAL MATCH (e:Employee {employment_id: row.employment_id})
                    FOREACH (_ IN CASE WHEN e IS NULL THEN [] ELSE [1] END |
                      MERGE (e)-[r:HAS_SKILL]->(s)
                      SET r.proficiency = row.proficiency
                    )
                    RETURN count(*) AS c
                    """,
                    {"rows": batch},
                )
                record = result.single()
                has_skill += int(record["c"]) if record else 0
            counts["HAS_SKILL"] = has_skill

            enrolled = 0
            for_plan = 0
            for batch in _batches(enrollments, batch_size):
                result = session.run(
                    """
                    UNWIND $rows AS row
                    MATCH (en:BenefitEnrollment {enrollment_id: row.enrollment_id})
                    OPTIONAL MATCH (e:Employee {employment_id: row.employment_id})
                    OPTIONAL MATCH (bp:BenefitPlan {plan_id: row.plan_id})
                    FOREACH (_ IN CASE WHEN e IS NULL THEN [] ELSE [1] END |
                      MERGE (e)-[:ENROLLED_IN]->(en)
                    )
                    FOREACH (_ IN CASE WHEN bp IS NULL THEN [] ELSE [1] END |
                      MERGE (en)-[:FOR_PLAN]->(bp)
                    )
                    RETURN count(*) AS c
                    """,
                    {"rows": batch},
                )
                record = result.single()
                enrolled += int(record["c"]) if record else 0
                for_plan += int(record["c"]) if record else 0
            counts["ENROLLED_IN"] = enrolled
            counts["FOR_PLAN"] = for_plan
    finally:
        driver.close()

    # Reviews last (largest); reuses dedicated loader
    review_summary = load_performance_reviews_from_silver(
        config_path=config_path,
        batch_size=batch_size,
        limit=review_limit,
    )
    counts["PerformanceReview"] = review_summary.get("reviews_loaded", 0)
    counts["REVIEWED_IN"] = review_summary.get("rel_attempts", 0)
    logger.info("Tier 2 load complete: %s", counts)
    return counts


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Load full Tier 2 graph entities from Silver")
    parser.add_argument("--config", default="phase2/config/pilot.yaml")
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--review-limit", type=int, default=None)
    args = parser.parse_args(argv)
    summary = load_tier2_from_silver(
        config_path=args.config,
        batch_size=args.batch_size,
        review_limit=args.review_limit,
    )
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
