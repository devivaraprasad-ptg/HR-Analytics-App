"""Neo4j Cypher templates for executive dashboard KPIs."""

from __future__ import annotations

QUERIES: dict[str, str] = {
    "active_headcount": """
MATCH (e:Employee)
WHERE e.worker_status = 'Active'
RETURN count(e) AS value
""",
    "vacancies_summary": """
MATCH (pos:Position {status: 'vacant'})-[:BELONGS_TO]->(d:Department)
WITH d, count(pos) AS vacant_count
ORDER BY vacant_count DESC
WITH collect({
  department_id: d.dept_id,
  department_name: d.name,
  vacant_count: vacant_count
}) AS ranked
RETURN reduce(total = 0, row IN ranked | total + row.vacant_count) AS total_vacant,
       ranked[0].department_name AS top_department,
       ranked[0].vacant_count AS top_department_vacancies,
       ranked[0..10] AS top_departments
""",
    "managers_over_span": """
MATCH (mgr:Employee)<-[:REPORTS_TO]-(a:Assignment)
WHERE a.is_current = true
WITH mgr, count(a) AS direct_report_count
WHERE direct_report_count > $span_threshold
RETURN count(mgr) AS value
""",
    "managers_over_span_list": """
MATCH (mgr:Employee)<-[:REPORTS_TO]-(a:Assignment)
WHERE a.is_current = true
WITH mgr, count(a) AS direct_report_count
WHERE direct_report_count > $span_threshold
RETURN mgr.employment_id AS manager_employment_id,
       mgr.worker_status AS manager_status,
       direct_report_count
ORDER BY direct_report_count DESC
LIMIT 20
""",
    "managers_zero_reports": """
MATCH (mgr:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:CLASSIFIED_AS]->(jp:JobProfile)
WHERE toLower(jp.title) CONTAINS 'manager'
   OR toLower(jp.title) CONTAINS 'director'
   OR toLower(jp.title) CONTAINS 'supervisor'
   OR toLower(jp.title) CONTAINS 'head of'
OPTIONAL MATCH (sub:Assignment {is_current: true})-[:REPORTS_TO]->(mgr)
WITH mgr, count(sub) AS direct_report_count
WHERE direct_report_count = 0
RETURN count(mgr) AS value
""",
    "managers_zero_reports_list": """
MATCH (mgr:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:CLASSIFIED_AS]->(jp:JobProfile)
WHERE toLower(jp.title) CONTAINS 'manager'
   OR toLower(jp.title) CONTAINS 'director'
   OR toLower(jp.title) CONTAINS 'supervisor'
   OR toLower(jp.title) CONTAINS 'head of'
OPTIONAL MATCH (sub:Assignment {is_current: true})-[:REPORTS_TO]->(mgr)
WITH mgr, jp, count(sub) AS direct_report_count
WHERE direct_report_count = 0
RETURN mgr.employment_id AS manager_employment_id,
       mgr.worker_status AS manager_status,
       jp.job_code AS job_code,
       jp.title AS job_title,
       direct_report_count
ORDER BY jp.title, mgr.employment_id
LIMIT 50
""",
    "salary_by_grade": """
MATCH (e:Employee)-[:HAS_COMPENSATION]->(cr:CompensationRecord)
MATCH (e)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:GRADED_AT]->(g:Grade)
OPTIONAL MATCH (pos)-[:CLASSIFIED_AS]->(jp:JobProfile)<-[:HAS_PROFILE]-(jf:JobFamily)
WITH e, g, cr, jf
WHERE $job_family_id IS NULL OR jf.job_family_id = $job_family_id
WITH e, g, max(cr.effective_date) AS latest_comp_date
MATCH (e)-[:HAS_COMPENSATION]->(cr2:CompensationRecord)
WHERE cr2.effective_date = latest_comp_date
RETURN g.grade_id AS grade_id,
       g.name AS grade_name,
       round(avg(cr2.base_salary), 2) AS avg_base_salary,
       count(DISTINCT e) AS employee_count
ORDER BY g.name
""",
    "pay_period_coverage": """
MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
RETURN pp.pay_period_id AS pay_period_id,
       pp.paygroup_id AS paygroup_id,
       pp.start_date AS period_start,
       pp.end_date AS period_end,
       pp.pay_date AS pay_date,
       count(ps) AS employees_with_payroll
ORDER BY pay_date DESC
LIMIT 30
""",
    "overtime_top_departments": """
MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:BELONGS_TO]->(d:Department)
MATCH (e)-[:HAS_TIMECARD]->(tc:TimecardSummary)
RETURN d.dept_id AS department_id,
       d.name AS department_name,
       round(sum(tc.overtime_hours), 2) AS total_overtime_hours,
       count(tc) AS timecard_count
ORDER BY total_overtime_hours DESC
LIMIT 10
""",
    "timecard_exceptions": """
MATCH (tc:TimecardSummary)
WHERE tc.exception_flag = true
RETURN count(tc) AS value
""",
    "headcount_by_job_family": """
MATCH (jf:JobFamily)-[:HAS_PROFILE]->(jp:JobProfile)
      <-[:CLASSIFIED_AS]-(pos:Position)
      <-[:FOR_POSITION]-(a:Assignment)
      <-[:HAS_ASSIGNMENT]-(e:Employee)
WHERE a.is_current = true
  AND e.worker_status = 'Active'
RETURN jf.job_family_id AS job_family_id,
       jf.name AS job_family_name,
       count(DISTINCT e) AS active_employees
ORDER BY active_employees DESC
""",
    "vacancies_top10": """
MATCH (pos:Position {status: 'vacant'})-[:BELONGS_TO]->(d:Department)
RETURN d.dept_id AS department_id,
       d.name AS department_name,
       count(pos) AS vacant_position_count
ORDER BY vacant_position_count DESC
LIMIT 10
""",
    "position_status_mix": """
MATCH (pos:Position)
RETURN pos.status AS status, count(pos) AS count
ORDER BY count DESC
""",
    "divisions_by_legal_entity": """
MATCH (le:LegalEntity)-[:HAS_DIVISION]->(div:Division)
RETURN le.name AS legal_entity_name, div.name AS division_name
ORDER BY le.name, div.name
""",
    "compensation_variance": """
MATCH (e:Employee)-[:HAS_COMPENSATION]->(cr:CompensationRecord)
MATCH (e)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:BELONGS_TO]->(d:Department)
MATCH (pos)-[:GRADED_AT]->(g:Grade)
WHERE $department_id IS NULL OR d.dept_id = $department_id
WITH e, d, g, max(cr.effective_date) AS latest_comp_date
MATCH (e)-[:HAS_COMPENSATION]->(cr2:CompensationRecord)
WHERE cr2.effective_date = latest_comp_date
WITH d, g, avg(cr2.base_salary) AS avg_salary,
     max(cr2.base_salary) - min(cr2.base_salary) AS salary_range,
     count(DISTINCT e) AS employee_count
WHERE employee_count >= $min_employees AND salary_range > 0
RETURN d.dept_id AS department_id,
       d.name AS department_name,
       g.name AS grade_name,
       round(avg_salary, 2) AS avg_salary,
       round(salary_range, 2) AS salary_range,
       employee_count
ORDER BY salary_range DESC
LIMIT 20
""",
    "top_pay_element": """
MATCH (ps:PayrollSummary)-[r:INCLUDES_ELEMENT]->(pe:PayElement)
RETURN pe.pay_element_code AS pay_element_code,
       pe.description AS description,
       pe.category AS category,
       round(sum(r.amount), 2) AS total_amount
ORDER BY total_amount DESC
LIMIT 10
""",
    "negative_net_pay": """
MATCH (ps:PayrollSummary)
WHERE ps.net_pay <= 0
RETURN count(ps) AS value
""",
    "avg_hours_per_period": """
MATCH (tc:TimecardSummary)
RETURN round(avg(tc.total_hours), 2) AS value
""",
    "fmla_approved": """
MATCH (ar:AbsenceRequest)
WHERE toUpper(ar.leave_type) CONTAINS 'FMLA'
  AND toLower(ar.status) = 'approved'
RETURN count(DISTINCT ar.employment_id) AS value
""",
    "rating_by_job_family": """
MATCH (e:Employee)-[:REVIEWED_IN]->(pr:PerformanceReview)
MATCH (e)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:CLASSIFIED_AS]->(jp:JobProfile)
      <-[:HAS_PROFILE]-(jf:JobFamily)
RETURN jf.job_family_id AS job_family_id,
       jf.name AS job_family_name,
       round(avg(pr.overall_rating), 2) AS avg_rating,
       count(pr) AS review_count,
       count(DISTINCT e) AS employees_reviewed
ORDER BY avg_rating DESC
""",
    "top_skills_high_performers": """
MATCH (e:Employee)-[:REVIEWED_IN]->(pr:PerformanceReview)
WHERE pr.overall_rating >= 4
MATCH (e)-[hs:HAS_SKILL]->(s:Skill)
RETURN s.skill_id AS skill_id,
       s.skill_name AS skill_name,
       s.category AS category,
       count(*) AS appearances
ORDER BY appearances DESC
LIMIT 15
""",
    "medical_enrollment_pct": """
MATCH (e:Employee)
WHERE e.worker_status = 'Active'
WITH count(e) AS active_total
MATCH (e2:Employee)-[:ENROLLED_IN]->(be:BenefitEnrollment)-[:FOR_PLAN]->(bp:BenefitPlan)
WHERE e2.worker_status = 'Active'
  AND toLower(bp.plan_type) CONTAINS 'medical'
WITH active_total, count(DISTINCT e2) AS enrolled
RETURN active_total,
       enrolled,
       CASE WHEN active_total = 0 THEN 0.0
            ELSE round(100.0 * enrolled / active_total, 2) END AS percent_enrolled
""",
    "terminated_rehired": """
MATCH (p:Person)-[:HAS_EMPLOYMENT]->(e:Employee)
WITH p, e ORDER BY e.hire_date ASC
WITH p, collect(e) AS spells
WHERE size(spells) > 1
UNWIND range(1, size(spells) - 1) AS idx
WITH p, spells[idx - 1] AS prior, spells[idx] AS rehire
WHERE prior.worker_status = 'Terminated'
  AND prior.termination_date IS NOT NULL
  AND date(rehire.hire_date) > date(prior.termination_date)
RETURN p.person_id AS person_id,
       prior.employment_id AS prior_employment_id,
       prior.termination_date AS termination_date,
       prior.worker_status AS prior_status,
       rehire.employment_id AS rehire_employment_id,
       rehire.hire_date AS rehire_date,
       rehire.worker_status AS rehire_status
ORDER BY p.person_id, rehire_date
LIMIT 50
""",
    "tier2_available": """
MATCH (pr:PerformanceReview)
RETURN count(pr) AS value
""",
    # --- Time-series insights (params: $start_date, $end_date) ---
    "insight_payroll_by_month": """
MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date)
WITH date(pp.pay_date).year AS y,
     date(pp.pay_date).month AS m,
     count(ps) AS employees_paid,
     round(sum(ps.gross_pay), 2) AS total_gross_pay,
     round(sum(ps.net_pay), 2) AS total_net_pay
RETURN y AS year,
       m AS month,
       employees_paid,
       total_gross_pay,
       total_net_pay
ORDER BY year ASC, month ASC
""",
    "insight_time_by_month": """
MATCH (tc:TimecardSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date)
WITH date(pp.pay_date).year AS y,
     date(pp.pay_date).month AS m,
     round(sum(tc.overtime_hours), 2) AS overtime_hours,
     sum(CASE WHEN tc.exception_flag = true THEN 1 ELSE 0 END) AS exception_count,
     round(avg(tc.total_hours), 2) AS avg_hours
RETURN y AS year,
       m AS month,
       overtime_hours,
       exception_count,
       avg_hours
ORDER BY year ASC, month ASC
""",
    "insight_hires_by_month": """
MATCH (e:Employee)
WHERE e.hire_date IS NOT NULL
  AND (date(e.hire_date) >= date($start_date) AND date(e.hire_date) <= date($end_date))
WITH date(e.hire_date).year AS y, date(e.hire_date).month AS m, count(*) AS hires
RETURN y AS year, m AS month, hires
ORDER BY year ASC, month ASC
""",
    "insight_terminations_by_month": """
MATCH (e:Employee)
WHERE e.termination_date IS NOT NULL
  AND (date(e.termination_date) >= date($start_date) AND date(e.termination_date) <= date($end_date))
WITH date(e.termination_date).year AS y, date(e.termination_date).month AS m, count(*) AS terminations
RETURN y AS year, m AS month, terminations
ORDER BY year ASC, month ASC
""",
    "insight_overtime_by_department": """
MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:BELONGS_TO]->(d:Department)
MATCH (e)-[:HAS_TIMECARD]->(tc:TimecardSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date)
RETURN d.dept_id AS department_id,
       d.name AS department_name,
       round(sum(tc.overtime_hours), 2) AS overtime_hours
ORDER BY overtime_hours DESC
LIMIT 24
""",
    "insight_exceptions_by_department": """
MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:BELONGS_TO]->(d:Department)
MATCH (e)-[:HAS_TIMECARD]->(tc:TimecardSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date)
  AND tc.exception_flag = true
RETURN d.dept_id AS department_id,
       d.name AS department_name,
       count(tc) AS exception_count
ORDER BY exception_count DESC
LIMIT 24
""",
    "insight_salary_by_grade": """
MATCH (e:Employee)-[:HAS_COMPENSATION]->(cr:CompensationRecord)
MATCH (e)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:GRADED_AT]->(g:Grade)
WITH e, g, max(cr.effective_date) AS latest_comp_date
MATCH (e)-[:HAS_COMPENSATION]->(cr2:CompensationRecord)
WHERE cr2.effective_date = latest_comp_date
RETURN g.name AS grade_name,
       round(avg(cr2.base_salary), 2) AS avg_base_salary,
       count(DISTINCT e) AS employee_count
ORDER BY grade_name
""",
    "list_paygroups": """
MATCH (pp:PayPeriod)
RETURN DISTINCT pp.paygroup_id AS paygroup_id
ORDER BY paygroup_id
""",
    "list_job_families": """
MATCH (jf:JobFamily)
RETURN jf.job_family_id AS job_family_id, jf.name AS job_family_name
ORDER BY jf.name
""",
    "list_departments": """
MATCH (d:Department)
RETURN d.dept_id AS department_id, d.name AS department_name
ORDER BY d.name
""",
    "insight_payroll_by_paygroup_month": """
MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date)
WITH pp.paygroup_id AS paygroup_id,
     date(pp.pay_date).year AS y,
     date(pp.pay_date).month AS m,
     count(ps) AS employees_paid,
     round(sum(ps.gross_pay), 2) AS total_gross_pay,
     round(sum(ps.net_pay), 2) AS total_net_pay
RETURN paygroup_id,
       y AS year,
       m AS month,
       employees_paid,
       total_gross_pay,
       total_net_pay
ORDER BY paygroup_id, year ASC, month ASC
""",
    "insight_time_by_paygroup_month": """
MATCH (tc:TimecardSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date)
WITH pp.paygroup_id AS paygroup_id,
     date(pp.pay_date).year AS y,
     date(pp.pay_date).month AS m,
     round(sum(tc.overtime_hours), 2) AS overtime_hours,
     sum(CASE WHEN tc.exception_flag = true THEN 1 ELSE 0 END) AS exception_count,
     round(avg(tc.total_hours), 2) AS avg_hours
RETURN paygroup_id,
       y AS year,
       m AS month,
       overtime_hours,
       exception_count,
       avg_hours
ORDER BY paygroup_id, year ASC, month ASC
""",
    "insight_hires_by_job_family_month": """
MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment)
      -[:FOR_POSITION]->(pos:Position)
      -[:CLASSIFIED_AS]->(jp:JobProfile)
      <-[:HAS_PROFILE]-(jf:JobFamily)
WHERE e.hire_date IS NOT NULL
  AND (date(e.hire_date) >= date($start_date) AND date(e.hire_date) <= date($end_date))
WITH jf.job_family_id AS job_family_id,
     jf.name AS job_family_name,
     date(e.hire_date).year AS y,
     date(e.hire_date).month AS m,
     count(DISTINCT e) AS hires
RETURN job_family_id, job_family_name, y AS year, m AS month, hires
ORDER BY job_family_name, year ASC, month ASC
""",
    "insight_terms_by_job_family_month": """
MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment)
      -[:FOR_POSITION]->(pos:Position)
      -[:CLASSIFIED_AS]->(jp:JobProfile)
      <-[:HAS_PROFILE]-(jf:JobFamily)
WHERE e.termination_date IS NOT NULL
  AND (date(e.termination_date) >= date($start_date) AND date(e.termination_date) <= date($end_date))
WITH jf.job_family_id AS job_family_id,
     jf.name AS job_family_name,
     date(e.termination_date).year AS y,
     date(e.termination_date).month AS m,
     count(DISTINCT e) AS terminations
RETURN job_family_id, job_family_name, y AS year, m AS month, terminations
ORDER BY job_family_name, year ASC, month ASC
""",
    # --- Range-scoped tab metrics ($start_date, $end_date) ---
    "range_pay_period_coverage": """
MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date)
RETURN pp.pay_period_id AS pay_period_id,
       pp.paygroup_id AS paygroup_id,
       toString(pp.start_date) AS period_start,
       toString(pp.end_date) AS period_end,
       toString(pp.pay_date) AS pay_date,
       count(ps) AS employees_with_payroll
ORDER BY pay_date DESC
LIMIT 40
""",
    "range_payroll_by_paygroup": """
MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date)
RETURN pp.paygroup_id AS paygroup_id,
       round(sum(ps.gross_pay), 2) AS total_gross_pay,
       round(sum(ps.net_pay), 2) AS total_net_pay,
       count(ps) AS employee_pay_records,
       count(DISTINCT pp) AS pay_periods
ORDER BY total_gross_pay DESC
""",
    "range_top_pay_element": """
MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date)
MATCH (ps)-[r:INCLUDES_ELEMENT]->(pe:PayElement)
RETURN pe.pay_element_code AS pay_element_code,
       pe.description AS description,
       pe.category AS category,
       round(sum(r.amount), 2) AS total_amount
ORDER BY total_amount DESC
LIMIT 10
""",
    "range_negative_net_pay": """
MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE (pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date))
  AND ps.net_pay <= 0
RETURN count(ps) AS value
""",
    "range_timecard_exceptions": """
MATCH (tc:TimecardSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE (pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date))
  AND tc.exception_flag = true
RETURN count(tc) AS value
""",
    "range_avg_hours": """
MATCH (tc:TimecardSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date)
RETURN round(avg(tc.total_hours), 2) AS value
""",
    "range_overtime_top_departments": """
MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:BELONGS_TO]->(d:Department)
MATCH (e)-[:HAS_TIMECARD]->(tc:TimecardSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE pp.pay_date >= date($start_date) AND pp.pay_date <= date($end_date)
RETURN d.dept_id AS department_id,
       d.name AS department_name,
       round(sum(tc.overtime_hours), 2) AS total_overtime_hours,
       count(tc) AS timecard_count
ORDER BY total_overtime_hours DESC
LIMIT 10
""",
    "range_fmla_approved": """
MATCH (ar:AbsenceRequest)
WHERE toUpper(ar.leave_type) CONTAINS 'FMLA'
  AND toLower(ar.status) = 'approved'
  AND (
    ar.start_date IS NULL
    OR (date(ar.start_date) >= date($start_date) AND date(ar.start_date) <= date($end_date))
  )
RETURN count(DISTINCT ar.employment_id) AS value
""",
    "range_salary_changes": """
MATCH (e:Employee)-[:HAS_COMPENSATION]->(cr:CompensationRecord)
WITH e, collect(cr.effective_date) AS dates
WHERE size(dates) > 1
  AND any(d IN dates WHERE date(d) >= date($start_date) AND date(d) <= date($end_date))
RETURN count(DISTINCT e) AS value
""",
    "range_hires_by_job_family": """
MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment)
      -[:FOR_POSITION]->(pos:Position)
      -[:CLASSIFIED_AS]->(jp:JobProfile)
      <-[:HAS_PROFILE]-(jf:JobFamily)
WHERE e.hire_date IS NOT NULL
  AND (date(e.hire_date) >= date($start_date) AND date(e.hire_date) <= date($end_date))
RETURN jf.job_family_id AS job_family_id,
       jf.name AS job_family_name,
       count(DISTINCT e) AS hires
ORDER BY hires DESC
LIMIT 12
""",
    "available_periods": """
MATCH (pp:PayPeriod)
WHERE pp.pay_date IS NOT NULL
WITH date(pp.pay_date).year AS y, date(pp.pay_date).month AS m
RETURN DISTINCT y AS year, m AS month
ORDER BY year ASC, month ASC
""",
    "range_terminated_rehired": """
MATCH (p:Person)-[:HAS_EMPLOYMENT]->(e:Employee)
WITH p, e ORDER BY e.hire_date ASC
WITH p, collect(e) AS spells
WHERE size(spells) > 1
UNWIND range(1, size(spells) - 1) AS idx
WITH p, spells[idx - 1] AS prior, spells[idx] AS rehire
WHERE prior.worker_status = 'Terminated'
  AND prior.termination_date IS NOT NULL
  AND date(rehire.hire_date) > date(prior.termination_date)
  AND date(rehire.hire_date) >= date($start_date) AND date(rehire.hire_date) <= date($end_date)
RETURN p.person_id AS person_id,
       prior.employment_id AS prior_employment_id,
       toString(prior.termination_date) AS termination_date,
       prior.worker_status AS prior_status,
       rehire.employment_id AS rehire_employment_id,
       toString(rehire.hire_date) AS rehire_date,
       rehire.worker_status AS rehire_status
ORDER BY rehire_date DESC
LIMIT 50
""",
    "period_payroll_totals": """
MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE date(pp.pay_date).year = $year AND date(pp.pay_date).month = $month
  AND ($paygroup_id IS NULL OR pp.paygroup_id = $paygroup_id)
RETURN count(ps) AS employees_paid,
       round(sum(ps.gross_pay), 2) AS total_gross_pay,
       round(sum(ps.net_pay), 2) AS total_net_pay
""",
    "period_time_totals": """
MATCH (tc:TimecardSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE date(pp.pay_date).year = $year AND date(pp.pay_date).month = $month
  AND ($paygroup_id IS NULL OR pp.paygroup_id = $paygroup_id)
RETURN round(sum(tc.overtime_hours), 2) AS overtime_hours,
       sum(CASE WHEN tc.exception_flag = true THEN 1 ELSE 0 END) AS exception_count
""",
    "period_payroll_by_paygroup": """
MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE date(pp.pay_date).year = $year AND date(pp.pay_date).month = $month
RETURN pp.paygroup_id AS paygroup_id,
       round(sum(ps.gross_pay), 2) AS total_gross_pay,
       count(ps) AS employees_paid
ORDER BY total_gross_pay DESC
""",
    "period_top_pay_elements": """
MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE date(pp.pay_date).year = $year AND date(pp.pay_date).month = $month
  AND ($paygroup_id IS NULL OR pp.paygroup_id = $paygroup_id)
MATCH (ps)-[r:INCLUDES_ELEMENT]->(pe:PayElement)
RETURN pe.pay_element_code AS pay_element_code,
       pe.description AS description,
       pe.category AS category,
       round(sum(r.amount), 2) AS total_amount
ORDER BY total_amount DESC
LIMIT 8
""",
}
