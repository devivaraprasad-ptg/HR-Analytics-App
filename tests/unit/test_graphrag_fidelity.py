"""Unit tests for GraphRAG question↔Cypher fidelity checks."""

from __future__ import annotations

from phase3.graphrag.fidelity import check_question_cypher_fidelity, fidelity_retry_hint


def test_active_engineering_requires_active_and_job_family():
    q = "How many active employees are in the Engineering job family?"
    bad = """
    MATCH (e:Employee)
    WHERE e.worker_status = 'Active'
    RETURN count(e) AS value
    """
    ok, violations = check_question_cypher_fidelity(q, bad)
    assert not ok
    assert "missing_job_family" in violations

    good = """
    MATCH (jf:JobFamily)-[:HAS_PROFILE]->(jp:JobProfile)
          <-[:CLASSIFIED_AS]-(pos:Position)
          <-[:FOR_POSITION]-(a:Assignment)
          <-[:HAS_ASSIGNMENT]-(e:Employee)
    WHERE a.is_current = true
      AND e.worker_status = 'Active'
      AND toLower(jf.name) CONTAINS 'engineering'
    RETURN count(DISTINCT e) AS active_employees
    """
    ok2, viol2 = check_question_cypher_fidelity(q, good)
    assert ok2, viol2


def test_employees_without_active_default_to_active_filter():
    q = "How many employees are in the Engineering job family?"
    missing = """
    MATCH (jf:JobFamily)-[:HAS_PROFILE]->(jp:JobProfile)
          <-[:CLASSIFIED_AS]-(pos:Position)
          <-[:FOR_POSITION]-(a:Assignment)
          <-[:HAS_ASSIGNMENT]-(e:Employee)
    WHERE a.is_current = true
      AND toLower(jf.name) CONTAINS 'engineering'
    RETURN count(DISTINCT e) AS employee_count
    """
    ok, violations = check_question_cypher_fidelity(q, missing)
    assert not ok
    assert "missing_active_filter" in violations

    good = """
    MATCH (jf:JobFamily)-[:HAS_PROFILE]->(jp:JobProfile)
          <-[:CLASSIFIED_AS]-(pos:Position)
          <-[:FOR_POSITION]-(a:Assignment)
          <-[:HAS_ASSIGNMENT]-(e:Employee)
    WHERE a.is_current = true
      AND e.worker_status = 'Active'
      AND toLower(jf.name) CONTAINS 'engineering'
    RETURN count(DISTINCT e) AS headcount
    """
    ok2, viol2 = check_question_cypher_fidelity(q, good)
    assert ok2, viol2


def test_all_statuses_does_not_require_active_filter():
    q = "How many employees are in the Engineering job family, including all statuses?"
    cypher = """
    MATCH (jf:JobFamily)-[:HAS_PROFILE]->(jp:JobProfile)
          <-[:CLASSIFIED_AS]-(pos:Position)
          <-[:FOR_POSITION]-(a:Assignment)
          <-[:HAS_ASSIGNMENT]-(e:Employee)
    WHERE a.is_current = true
      AND toLower(jf.name) CONTAINS 'engineering'
    RETURN count(DISTINCT e) AS employee_count
    """
    ok, violations = check_question_cypher_fidelity(q, cypher)
    assert ok, violations
    assert "missing_active_filter" not in violations


def test_inactive_rejects_active_only_filter():
    q = "how many inactive employees"
    bad = """
    MATCH (e:Employee)
    WHERE e.worker_status = 'Active'
    RETURN count(e) AS value
    """
    ok, violations = check_question_cypher_fidelity(q, bad)
    assert not ok
    assert "inactive_but_active_only" in violations


def test_highest_requires_desc():
    q = "Which departments have the highest overtime hours?"
    bad = """
    MATCH (e:Employee)-[:HAS_TIMECARD]->(tc:TimecardSummary)
    RETURN sum(tc.overtime_hours) AS total
    """
    ok, violations = check_question_cypher_fidelity(q, bad)
    assert not ok
    assert "missing_order_desc" in violations

    good = bad + "\nORDER BY total DESC\nLIMIT 10"
    ok2, _ = check_question_cypher_fidelity(q, good)
    assert ok2


def test_fewest_rejects_desc():
    q = "Which department has the fewest open vacant positions?"
    bad = """
    MATCH (pos:Position {status: 'vacant'})-[:BELONGS_TO]->(d:Department)
    RETURN d.name AS department_name, count(pos) AS vacant_position_count
    ORDER BY vacant_position_count DESC
    LIMIT 10
    """
    ok, violations = check_question_cypher_fidelity(q, bad)
    assert not ok
    assert "wrong_order_desc_for_lowest" in violations

    good = bad.replace("DESC", "ASC")
    ok2, _ = check_question_cypher_fidelity(q, good)
    assert ok2


def test_this_year_rejects_invented_month():
    q = "What is the company gross pay for this year?"
    bad = """
    MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
    WHERE date(pp.pay_date).year = date().year
      AND date(pp.pay_date).month = date().month
    RETURN sum(ps.gross_pay) AS total_gross_pay
    """
    ok, violations = check_question_cypher_fidelity(q, bad)
    assert not ok
    assert "invented_month_filter" in violations

    good = """
    MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
    WHERE date(pp.pay_date).year = date().year
    RETURN sum(ps.gross_pay) AS total_gross_pay
    """
    ok2, _ = check_question_cypher_fidelity(q, good)
    assert ok2


def test_fidelity_retry_hint_mentions_active():
    hint = fidelity_retry_hint(["missing_active_filter", "missing_job_family"])
    assert "ACTIVE" in hint.upper()
    assert "JobFamily" in hint or "job family" in hint.lower()


def test_rehire_rejects_multi_spell_only():
    q = "How many people have been rehired?"
    bad = """
    MATCH (p:Person)-[:HAS_EMPLOYMENT]->(e1:Employee)
    WITH p, collect(e1) AS employments
    WHERE size(employments) > 1
    RETURN count(DISTINCT p) AS rehired_employees
    """
    ok, violations = check_question_cypher_fidelity(q, bad)
    assert not ok
    assert "rehire_missing_terminated" in violations
    assert "rehire_missing_termination_date" in violations
    assert "rehire_missing_hire_after_term" in violations

    good = """
    MATCH (p:Person)-[:HAS_EMPLOYMENT]->(e:Employee)
    WITH p, e ORDER BY e.hire_date ASC
    WITH p, collect(e) AS spells
    WHERE size(spells) > 1
    UNWIND range(1, size(spells) - 1) AS idx
    WITH p, spells[idx - 1] AS prior, spells[idx] AS rehire
    WHERE prior.worker_status = 'Terminated'
      AND prior.termination_date IS NOT NULL
      AND date(rehire.hire_date) > date(prior.termination_date)
    RETURN count(DISTINCT p) AS rehired_people
    """
    ok2, viol2 = check_question_cypher_fidelity(q, good)
    assert ok2, viol2

    hint = fidelity_retry_hint(["rehire_missing_terminated"])
    assert "Terminated" in hint
    assert "size(employments)" in hint
