"""Fidelity checks must not force JobFamily when the user asked about a department."""

from __future__ import annotations

from phase3.graphrag.fidelity import check_question_cypher_fidelity


def test_engineering_department_division_does_not_require_job_family():
    question = "To which division does the Engineering department belong?"
    cypher = """
MATCH (div:Division)-[:HAS_DEPARTMENT]->(d:Department)
WHERE toLower(d.name) CONTAINS 'engineering'
RETURN div.name AS division_name, d.name AS department_name
""".strip()
    ok, violations = check_question_cypher_fidelity(question, cypher)
    assert ok is True
    assert "missing_job_family" not in violations


def test_engineering_job_family_still_requires_job_family_label():
    question = "How many active employees are in the Engineering job family?"
    cypher = """
MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
WHERE e.worker_status = 'Active'
RETURN count(e) AS c
""".strip()
    ok, violations = check_question_cypher_fidelity(question, cypher)
    assert ok is False
    assert "missing_job_family" in violations
