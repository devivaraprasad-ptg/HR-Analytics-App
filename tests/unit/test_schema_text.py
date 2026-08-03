"""Generate schema text from ontology."""

from __future__ import annotations

from phase3.graphrag.schema_text import build_schema_text


def test_schema_text_includes_key_labels():
    text = build_schema_text()
    assert "Employee" in text
    assert "PayrollSummary" in text
    assert "REPORTS_TO" in text
    assert "time_punch" in text.lower() or "NOT in the graph" in text


def test_schema_text_discriminates_near_duplicate_employee_counts():
    text = build_schema_text()
    assert "Question fidelity" in text or "NEVER add filters" in text
    assert "How many active employees are in the <JOB_FAMILY> job family?" in text
    assert "How many employees are in the <JOB_FAMILY> job family?" in text
    assert "DEFAULT headcount" in text
    assert "including all statuses" in text
    assert "fewest open vacant positions" in text
    assert "What is the average base salary by grade?" in text
    assert "GRADED_AT" in text
    assert "lowest overtime hours" in text
    assert "gross pay for this year" in text


def test_schema_text_covers_workforce_patterns():
    text = build_schema_text()
    assert "How many active and inactive employees are in each job family?" in text
    assert "Show active versus inactive headcount by department." in text
    assert "What is the headcount by department?" in text
    assert "Which departments have the largest workforce?" in text
    assert "Which managers have no direct reports?" in text
    assert "Never invent worker_status = 'Inactive'" in text
    assert "group or break out by Employee.worker_status" in text
    assert "Headcount by department" in text
    assert "Active, Terminated, On Leave" in text
    assert "worker_status = 'Active'" in text


def test_schema_text_teaches_terminated_on_leave_latest_assignment():
    text = build_schema_text()
    assert (
        "How many terminated and on leave employees are in each department?"
        in text
    )
    assert "do NOT have Assignment.is_current = true" in text
    assert "effective_end_date" in text
    assert "Terminated/On Leave have no is_current = true" in text


def test_schema_text_teaches_job_family_vs_department_and_connected_payroll():
    text = build_schema_text()
    assert "What is the headcount in <JOB_FAMILY>?" in text
    assert "map to JobFamily" in text
    assert "unless the user explicitly says 'department'" in text
    assert "What is the highest pay this year for <JOB_FAMILY> employees?" in text
    assert "HAS_PAYROLL_SUMMARY" in text
    assert "Never MATCH PayrollSummary unconnected" in text
    assert "PayrollSummary.gross_pay" in text


def test_schema_text_teaches_threshold_after_aggregation():
    text = build_schema_text()
    assert "List job families with more than <N> active employees." in text
    assert "Do not use SQL HAVING" in text
    assert "WITH jf, count(DISTINCT e) AS active_employees" in text
    assert "WHERE active_employees > <N>" in text


def test_schema_text_teaches_promotion_and_span_over_time():
    text = build_schema_text()
    assert (
        "Which job families have the highest promotion rate into management positions?"
        in text
    )
    assert (
        "Which managers have the largest span of control, and how has that changed over the last year?"
        in text
    )
    assert "successive Assignments" in text or "Promotion / promotion rate" in text
    assert "effective_start / effective_end" in text
    assert "span change over time" in text.lower() or "Span change over time" in text
    assert "promotions_into_management" in text
    assert "span_delta" in text


def test_schema_text_teaches_rehire_via_employment_spells():
    text = build_schema_text()
    assert "How many people were rehired after termination?" in text
    assert "How many employees got rehired?" in text
    assert "How many employees were rehired?" in text
    assert "How many people have been rehired?" in text
    assert "NEVER count only size(employments) > 1" in text
    assert (
        "Which employees terminated and were rehired, and in which department did rehiring happen?"
        in text
    )
    assert "HAS_EMPLOYMENT" in text
    assert "NEVER define rehire as one Employee that is Active with termination_date set" in text
    assert "NEVER filter rehire.termination_date IS NULL" in text
    assert "rehire_department" in text
    assert "Person -[:HAS_EMPLOYMENT]-> Employee" in text
    assert "Include rehires even if the later spell was later terminated" in text


def test_schema_text_includes_pay_element_and_attendance_examples():
    text = build_schema_text()
    assert "Which pay element contributes the most to gross pay overall?" in text
    assert "INCLUDES_ELEMENT" in text
    assert "Where are attendance issues or timecard exceptions concentrated?" in text
    assert "exception_flag" in text
    assert "average performance rating by department" in text
