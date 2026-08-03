"""Tests for neo4j-admin CSV header helpers."""

from __future__ import annotations

import pandas as pd

from phase3.export.export_io import (
    format_neo4j_boolean_columns,
    neo4j_boolean_value,
    neo4j_property_header,
    node_csv_header,
    rel_csv_header,
)


def test_node_csv_header_id_column():
    headers = node_csv_header("employment_id", "Employee", ["employment_id", "hire_date", "worker_status"])
    assert headers[0] == "employment_id:ID(Employee)"
    assert "hire_date:date" in headers
    assert headers[-1] == ":LABEL"


def test_rel_csv_header_reports_to_edge_dates():
    headers = rel_csv_header(
        "Assignment",
        "Employee",
        {"effective_start": "effective_start_date", "effective_end": "effective_end_date"},
    )
    assert headers[0] == ":START_ID(Assignment)"
    assert headers[1] == ":END_ID(Employee)"
    assert "effective_start:date" in headers
    assert "effective_end:date" in headers
    assert headers[-1] == ":TYPE"


def test_rel_csv_header_includes_element_amount():
    headers = rel_csv_header("PayrollSummary", "PayElement", {"amount": "amount"})
    assert "amount:float" in headers


def test_neo4j_property_header_types():
    assert neo4j_property_header("hire_date", "Employee") == "hire_date:date"
    assert neo4j_property_header("gross_pay", "PayrollSummary") == "gross_pay:float"
    assert neo4j_property_header("exception_flag", "TimecardSummary") == "exception_flag:boolean"
    assert neo4j_property_header("paygroup_id", "Employee") == "paygroup_id"


def test_neo4j_boolean_value_lowercase():
    assert neo4j_boolean_value(True) == "true"
    assert neo4j_boolean_value(False) == "false"
    assert neo4j_boolean_value("True") == "true"
    assert neo4j_boolean_value("FALSE") == "false"


def test_format_neo4j_boolean_columns():
    df = pd.DataFrame({"is_current:boolean": [True, False], "name": ["a", "b"]})
    out = format_neo4j_boolean_columns(df)
    assert list(out["is_current:boolean"]) == ["true", "false"]
