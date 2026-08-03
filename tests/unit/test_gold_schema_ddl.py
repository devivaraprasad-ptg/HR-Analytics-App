"""Tests for Neo4j constraint DDL generation."""

from __future__ import annotations

from phase3.export.schema_ddl import generate_constraints
from phase3.mapping import load_node_mappings


def test_generate_constraints_includes_all_labels():
    ddl = generate_constraints()
    spec = load_node_mappings()
    for node in spec["nodes"]:
        assert node["label"] in ddl
        assert node["id_field"] in ddl
        assert "IS UNIQUE" in ddl


def test_tier1_constraints_exclude_tier2_labels():
    ddl_t1 = generate_constraints(tier=1)
    ddl_all = generate_constraints()
    assert "PerformanceReview" not in ddl_t1
    assert "PerformanceReview" in ddl_all
    assert ddl_t1.count("CREATE CONSTRAINT") == 19
    assert ddl_all.count("CREATE CONSTRAINT") == 24


def test_employee_constraint_format():
    ddl = generate_constraints(tier=1)
    assert "FOR (n:Employee) REQUIRE n.employment_id IS UNIQUE" in ddl
