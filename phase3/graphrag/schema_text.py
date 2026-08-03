"""Build LLM-facing schema description from gold_ontology.yaml."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

ONTOLOGY_PATH = Path(__file__).resolve().parents[2] / "schemas" / "gold_ontology.yaml"

# Summary-node edges exist in the loaded graph but are omitted from gold_ontology relationships.
SUMMARY_RELATIONSHIPS = [
    "Employee -[:HAS_TIMECARD]-> TimecardSummary",
    "TimecardSummary -[:FOR_PERIOD]-> PayPeriod",
    "Employee -[:HAS_PAYROLL_SUMMARY]-> PayrollSummary",
    "PayrollSummary -[:FOR_PERIOD]-> PayPeriod",
    "PayrollSummary -[:INCLUDES_ELEMENT {amount}]-> PayElement",
]

CANONICAL_PATTERNS = [
    "Employee -[:HAS_ASSIGNMENT]-> Assignment -[:FOR_POSITION]-> Position -[:BELONGS_TO]-> Department",
    "Employee -[:HAS_ASSIGNMENT]-> Assignment -[:FOR_POSITION]-> Position -[:CLASSIFIED_AS]-> JobProfile <-[:HAS_PROFILE]- JobFamily",
    "Employee -[:HAS_ASSIGNMENT]-> Assignment -[:FOR_POSITION]-> Position -[:GRADED_AT]-> Grade",
    "Assignment -[:REPORTS_TO {effective_start, effective_end}]-> Employee (manager). "
    "Direction: report Assignment → manager Employee. Use edge dates for historical span.",
    "Employee -[:HAS_TIMECARD]-> TimecardSummary (properties: overtime_hours, total_hours, exception_flag)",
    "Employee -[:HAS_COMPENSATION]-> CompensationRecord (base_salary, effective_date)",
    "LegalEntity -[:HAS_DIVISION]-> Division -[:HAS_DEPARTMENT]-> Department",
    "Person -[:HAS_EMPLOYMENT]-> Employee (one Person may have multiple Employee employment spells; "
    "rehire = later spell after a Terminated prior spell).",
    "Position {status:'vacant'} -[:BELONGS_TO]-> Department for vacancy counts",
    "Employee -[:REVIEWED_IN]-> PerformanceReview (overall_rating, review_text) — Tier 2",
    "Employee -[:HAS_SKILL]-> Skill — Tier 2",
    "Employee -[:ENROLLED_IN]-> BenefitEnrollment -[:FOR_PLAN]-> BenefitPlan — Tier 2",
    "Rehire = Person -[:HAS_EMPLOYMENT]-> Employee (e1) AND Person -[:HAS_EMPLOYMENT]-> Employee (e2), "
    "same Person, e1.termination_date IS NOT NULL AND e2.hire_date > e1.termination_date. "
    "There is NO employee_type = 'Rehired' value and NO single-Employee-record way to detect a rehire "
    "— it always requires two Employee nodes for the same Person.",
]

FORBIDDEN_RELATIONSHIPS = [
    "HAS_POSITION",
    "REPORTED_TO",
    "HAS_DEPARTMENT from Position",
    "WORKS_IN",
    "IN_DEPARTMENT",
    "EMPLOYED_BY",
]


@dataclass(frozen=True)
class VocabEntry:
    """One row of a word → graph-element lookup table.

    `graph` names the Cypher function, node label, relationship pattern, or
    `Label.property` that the trigger words resolve to. `triggers` lists the
    natural-language words/phrases a real question uses. This table is meant
    to be consulted BEFORE writing Cypher — see the "How to process a
    question" section rendered ahead of it.
    """

    graph: str
    triggers: list[str]
    note: str = ""


# Step 1 of query construction: fix the aggregation / ranking direction.
FUNCTION_VOCAB: list[VocabEntry] = [
    VocabEntry(
        "count(...) / count(DISTINCT ...)",
        ["how many", "number of", "count", "headcount", "total number of"],
        "Counts matched entities. 'Total number of X' is still count(), not sum().",
    ),
    VocabEntry(
        "sum(...)",
        ["total", "sum", "combined", "aggregate"],
        "Sums a numeric property (pay, hours, amount) across matches — only when the "
        "word after 'total' is a measurable amount, not an entity. 'Total employees' "
        "is count(); 'total gross pay' is sum(ps.gross_pay).",
    ),
    VocabEntry(
        "avg(...)",
        ["average", "avg", "mean"],
        "Averages a numeric property across matches.",
    ),
    VocabEntry(
        "max(...) — OR aggregate + ORDER BY ... DESC for a per-group ranking",
        ["highest", "most", "largest", "maximum", "greatest", "top"],
        "Use max() for one highest value across all matches (e.g. 'highest pay this "
        "year'). Use per-group aggregate + ORDER BY ... DESC [LIMIT] when ranking "
        "groups (e.g. 'which department has the highest overtime').",
    ),
    VocabEntry(
        "min(...) — OR aggregate + ORDER BY ... ASC for a per-group ranking",
        ["lowest", "fewest", "smallest", "minimum", "least"],
        "Mirrors 'highest': min() for one lowest value, ORDER BY ... ASC when ranking groups.",
    ),
]

# Step 2 of query construction: fix which node/relationship/property each noun means.
ENTITY_VOCAB: list[VocabEntry] = [
    VocabEntry(
        "Employee",
        ["employee", "employees", "worker", "workers", "staff", "headcount", "people"],
        "Default subject of a count unless another node is clearly named.",
    ),
    VocabEntry(
        "Person",
        ["person", "individual", "same person"],
        "One Person can have 2+ Employee employment spells — the key to rehire questions.",
    ),
    VocabEntry(
        "Department",
        ["department", "dept"],
        "Only when the user explicitly says 'department'. Position -[:BELONGS_TO]-> Department.",
    ),
    VocabEntry(
        "JobFamily",
        ["job family", "family", "function", "org area"],
        "Bare area names (Engineering, Finance, Sales, HR, Legal, Marketing, Product, "
        "Data, IT, Admin, Customer Success) default here unless 'department' is said.",
    ),
    VocabEntry(
        "Position",
        ["position", "role", "job opening"],
        "Assignment -[:FOR_POSITION]-> Position. status='vacant' for open positions.",
    ),
    VocabEntry(
        "Grade",
        ["grade", "pay grade", "band", "salary grade"],
        "Position -[:GRADED_AT]-> Grade.",
    ),
    VocabEntry(
        "Division",
        ["division"],
        "LegalEntity -[:HAS_DIVISION]-> Division -[:HAS_DEPARTMENT]-> Department.",
    ),
    VocabEntry("LegalEntity", ["legal entity", "entity", "company"], ""),
    VocabEntry(
        "Location",
        ["location", "site", "region", "city"],
        "Department -[:LOCATED_AT]-> Location.",
    ),
    VocabEntry(
        "JobProfile",
        ["title", "job title", "job profile", "role title"],
        "Position -[:CLASSIFIED_AS]-> JobProfile <-[:HAS_PROFILE]- JobFamily.",
    ),
    VocabEntry(
        "CompensationRecord.base_salary",
        ["salary", "base salary", "base pay", "compensation"],
        "Employee -[:HAS_COMPENSATION]-> CompensationRecord. "
        "Distinct from payroll gross/net pay — do not mix the two.",
    ),
    VocabEntry(
        "PayrollSummary.gross_pay / net_pay",
        ["pay", "gross pay", "net pay", "payroll", "earnings"],
        "Default for bare 'pay' unless the user says salary/compensation/base pay. "
        "Employee -[:HAS_PAYROLL_SUMMARY]-> PayrollSummary -[:FOR_PERIOD]-> PayPeriod.",
    ),
    VocabEntry(
        "TimecardSummary.overtime_hours / total_hours",
        ["overtime", "hours", "time worked", "timecard"],
        "Employee -[:HAS_TIMECARD]-> TimecardSummary.",
    ),
    VocabEntry(
        "Assignment -[:REPORTS_TO]-> Employee",
        ["manager", "reports to", "direct report", "direct reports", "span of control", "team size"],
        "Direction is report Assignment → manager Employee — never Employee→Employee.",
    ),
    VocabEntry(
        "Person -[:HAS_EMPLOYMENT]-> Employee (2+ spells)",
        ["rehire", "rehired", "boomerang", "came back", "returned after termination"],
        "Always two Employee nodes for one Person — never a single-Employee-record concept.",
    ),
    VocabEntry(
        "Successive Assignment rows ordered by effective_start_date",
        ["promotion", "promoted", "moved into management", "promotion rate"],
        "Compare consecutive Assignment.effective_start_date rows for the same Employee.",
    ),
    VocabEntry(
        "Position {status: 'vacant'}",
        ["vacancy", "vacancies", "vacant", "open position", "open positions"],
        "The status value is 'vacant' — never 'open'.",
    ),
    VocabEntry("AbsenceRequest", ["absence", "leave", "time off", "PTO"], ""),
    VocabEntry(
        "PerformanceReview",
        ["performance", "review", "rating"],
        "Tier 2 — Employee -[:REVIEWED_IN]-> PerformanceReview.",
    ),
    VocabEntry("Goal", ["goal", "objective"], "Tier 2."),
    VocabEntry(
        "Skill",
        ["skill", "skillset", "competency"],
        "Tier 2 — Employee -[:HAS_SKILL]-> Skill.",
    ),
    VocabEntry(
        "BenefitPlan / BenefitEnrollment",
        ["benefit", "benefits", "enrolled", "enrollment", "coverage", "plan"],
        "Tier 2 — Employee -[:ENROLLED_IN]-> BenefitEnrollment -[:FOR_PLAN]-> BenefitPlan.",
    ),
]


def _render_vocab_table(title: str, entries: list[VocabEntry]) -> str:
    lines = [f"### {title}"]
    for entry in entries:
        triggers = " / ".join(f"'{t}'" for t in entry.triggers)
        line = f"- {triggers} → {entry.graph}"
        if entry.note:
            line += f" — {entry.note}"
        lines.append(line)
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Reusable Cypher fragments for the few-shot examples below.
#
# Several canonical traversals (job-family-by-current-assignment, department-
# by-current-assignment, "pick each employee's latest assignment", rehire)
# recur across many examples. Defining them once means a future fix to one of
# these join shapes (e.g. the Department/JobFamily disambiguation bug, or the
# rehire pattern) automatically propagates to every example that uses it,
# instead of needing to find and edit N near-duplicate blocks by hand.
# --------------------------------------------------------------------------- #

_JF_MATCH = """MATCH (jf:JobFamily)-[:HAS_PROFILE]->(jp:JobProfile)
      <-[:CLASSIFIED_AS]-(pos:Position)
      <-[:FOR_POSITION]-(a:Assignment)
      <-[:HAS_ASSIGNMENT]-(e:Employee)"""

_JF_CURRENT = f"{_JF_MATCH}\nWHERE a.is_current = true"

_DEPT_MATCH = """MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment)
      -[:FOR_POSITION]->(pos:Position)
      -[:BELONGS_TO]->(d:Department)"""

_DEPT_CURRENT = """MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:BELONGS_TO]->(d:Department)"""

_LATEST_PICK_JF = """WITH e, a, jf
ORDER BY e.employment_id, a.effective_end_date DESC, a.effective_start_date DESC
WITH e, collect(jf)[0] AS jf"""

_LATEST_PICK_DEPT = """WITH e, a, d
ORDER BY e.employment_id, a.effective_end_date DESC, a.effective_start_date DESC
WITH e, collect(d)[0] AS d"""

# Rehire = same Person, 2+ Employee spells, prior spell Terminated before the next hire.
_REHIRE_BASE = """MATCH (p:Person)-[:HAS_EMPLOYMENT]->(e:Employee)
WITH p, e ORDER BY e.hire_date ASC
WITH p, collect(e) AS spells
WHERE size(spells) > 1
UNWIND range(1, size(spells) - 1) AS idx
WITH p, spells[idx - 1] AS prior, spells[idx] AS rehire
WHERE prior.worker_status = 'Terminated'
  AND prior.termination_date IS NOT NULL
  AND date(rehire.hire_date) > date(prior.termination_date)"""


@dataclass(frozen=True)
class Example:
    """One few-shot question -> Cypher pattern.

    `questions` is usually one phrasing; a few concepts (e.g. rehire) list
    several near-duplicate phrasings that must all resolve to the same Cypher,
    which is itself a guard against the "same intent, different Cypher"
    inconsistency class.
    """

    questions: list[str]
    cypher: str
    note: str = ""


EXAMPLES: list[Example] = [
    Example(
        questions=["How many active employees are in the <JOB_FAMILY> job family?"],
        cypher=f"""{_JF_CURRENT}
  AND e.worker_status = 'Active'
  AND toLower(jf.name) CONTAINS '<job_family_lower>'
RETURN jf.name AS job_family_name, count(DISTINCT e) AS active_employees""",
    ),
    Example(
        questions=[
            "How many employees are in the <JOB_FAMILY> job family?",
            "What is the headcount in <JOB_FAMILY>?",
        ],
        note=(
            "DEFAULT headcount: Active + is_current. Bare 'employees' / 'headcount' without "
            "'all' / 'including terminated' / status mix still uses Active."
        ),
        cypher=f"""{_JF_CURRENT}
  AND e.worker_status = 'Active'
  AND toLower(jf.name) CONTAINS '<job_family_lower>'
RETURN jf.name AS job_family_name, count(DISTINCT e) AS headcount""",
    ),
    Example(
        questions=[
            "How many employees are in the <JOB_FAMILY> job family, including all statuses?",
            "How many total employees are in the <JOB_FAMILY> job family?",
            "What is the total number of employees in <JOB_FAMILY> (active and inactive)?",
        ],
        note=(
            "TOTAL / all statuses = Active + Terminated + On Leave. "
            "Do NOT filter worker_status = Active. Do NOT require is_current = true "
            "(inactive have no current assignment) — use latest Assignment per employee."
        ),
        cypher=f"""{_JF_MATCH}
WHERE toLower(jf.name) CONTAINS '<job_family_lower>'
{_LATEST_PICK_JF}
RETURN jf.name AS job_family_name, count(e) AS total_employees""",
    ),
    Example(
        questions=[
            "How many inactive employees are in the <JOB_FAMILY> job family?",
            "inactive employees in <JOB_FAMILY>?",
        ],
        note=(
            "Inactive = Terminated + On Leave. Use latest Assignment for job family — "
            "never Assignment.is_current = true."
        ),
        cypher=f"""{_JF_MATCH}
WHERE e.worker_status IN ['Terminated', 'On Leave']
  AND toLower(jf.name) CONTAINS '<job_family_lower>'
{_LATEST_PICK_JF}
RETURN jf.name AS job_family_name, count(e) AS inactive_employee_count""",
    ),
    Example(
        questions=["List job families with more than <N> active employees."],
        note="threshold after aggregation — WITH count … WHERE count > N; Neo4j has no SQL HAVING.",
        cypher=f"""{_JF_CURRENT}
  AND e.worker_status = 'Active'
WITH jf, count(DISTINCT e) AS active_employees
WHERE active_employees > <N>
RETURN jf.name AS job_family_name, active_employees
ORDER BY active_employees DESC""",
    ),
    Example(
        questions=["How many active and inactive employees are in each job family?"],
        note="status mix — use latest assignment per employee; Terminated/On Leave never have is_current = true.",
        cypher=f"""{_JF_MATCH}
{_LATEST_PICK_JF}
RETURN jf.name AS job_family_name,
       e.worker_status AS worker_status,
       count(*) AS employee_count
ORDER BY job_family_name, worker_status""",
    ),
    Example(
        questions=["Show active versus inactive headcount by department."],
        note="latest assignment per employee — do not filter is_current = true for status mix.",
        cypher=f"""{_DEPT_MATCH}
{_LATEST_PICK_DEPT}
RETURN d.name AS department_name,
       e.worker_status AS worker_status,
       count(*) AS employee_count
ORDER BY department_name, worker_status""",
    ),
    Example(
        questions=[
            "How many inactive employees are there?",
            "What about inactive employees?",
            "How many employees are inactive?",
        ],
        note=(
            "Inactive is NOT a worker_status value. Use Terminated + On Leave. "
            "Do NOT filter Assignment.is_current = true (inactive have no current assignment)."
        ),
        cypher="""MATCH (e:Employee)
WHERE e.worker_status IN ['Terminated', 'On Leave']
RETURN count(e) AS inactive_employee_count""",
    ),
    Example(
        questions=["How many terminated and on leave employees are in each department? Sort highest to lowest."],
        note="Terminated/On Leave have no is_current = true — use latest assignment.",
        cypher=f"""{_DEPT_MATCH}
WHERE e.worker_status IN ['Terminated', 'On Leave']
{_LATEST_PICK_DEPT}
RETURN d.name AS department_name,
       e.worker_status AS worker_status,
       count(*) AS employee_count
ORDER BY employee_count DESC, department_name, worker_status""",
    ),
    Example(
        questions=["What is the headcount by department?"],
        note="DEFAULT headcount is Active + current assignments.",
        cypher=f"""{_DEPT_CURRENT}
WHERE e.worker_status = 'Active'
RETURN d.name AS department_name, count(DISTINCT e) AS headcount
ORDER BY headcount DESC""",
    ),
    Example(
        questions=["Which departments have the largest workforce?"],
        note="DEFAULT workforce size = Active + current assignments.",
        cypher=f"""{_DEPT_CURRENT}
WHERE e.worker_status = 'Active'
RETURN d.name AS department_name, count(DISTINCT e) AS employee_count
ORDER BY employee_count DESC
LIMIT 10""",
    ),
    Example(
        questions=["Which managers have no direct reports?"],
        cypher="""MATCH (mgr:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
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
       jp.title AS job_title,
       direct_report_count
ORDER BY jp.title, mgr.employment_id
LIMIT 50""",
    ),
    Example(
        questions=["Which department has the most open vacant positions?"],
        cypher="""MATCH (pos:Position {status: 'vacant'})-[:BELONGS_TO]->(d:Department)
RETURN d.name AS department_name, count(pos) AS vacant_position_count
ORDER BY vacant_position_count DESC
LIMIT 10""",
    ),
    Example(
        questions=["Which department has the fewest open vacant positions?"],
        cypher="""MATCH (pos:Position {status: 'vacant'})-[:BELONGS_TO]->(d:Department)
RETURN d.name AS department_name, count(pos) AS vacant_position_count
ORDER BY vacant_position_count ASC
LIMIT 10""",
    ),
    Example(
        questions=["What is the average base salary by grade?"],
        note="use CompensationRecord.base_salary + Position -[:GRADED_AT]-> Grade.\n Prefer current Assignment. Do NOT use PayrollSummary for base salary.",
        cypher="""MATCH (e:Employee)-[:HAS_COMPENSATION]->(cr:CompensationRecord)
MATCH (e)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:GRADED_AT]->(g:Grade)
RETURN g.name AS grade_name,
       round(avg(cr.base_salary), 2) AS avg_base_salary,
       count(DISTINCT e) AS employee_count
ORDER BY g.name""",
    ),
    Example(
        questions=[
            "List all grades",
            "Can you show me all grade levels we have?",
            "What pay levels / salary grades exist?",
        ],
        note="Grade.name values look like Grade-1 … Grade-8 (not bare '8').",
        cypher="""MATCH (g:Grade)
RETURN g.name AS grade_name,
       g.grade_id AS grade_id,
       g.min_salary AS min_salary,
       g.max_salary AS max_salary
ORDER BY g.name""",
    ),
    Example(
        questions=[
            "How many active employees are on grade 8?",
            "On grade 8 how many employees do we have?",
        ],
        note=(
            "Match Grade-8 via toLower(g.name) CONTAINS 'grade-8' (or = 'grade-8'). "
            "Never filter g.name = '8' alone."
        ),
        cypher="""MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:GRADED_AT]->(g:Grade)
WHERE e.worker_status = 'Active'
  AND toLower(g.name) CONTAINS 'grade-8'
RETURN g.name AS grade_name, count(DISTINCT e) AS active_employees""",
    ),
    Example(
        questions=[
            "List active employee counts under each grade",
            "How many active employees under each grade?",
        ],
        cypher="""MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:GRADED_AT]->(g:Grade)
WHERE e.worker_status = 'Active'
RETURN g.name AS grade_name, count(DISTINCT e) AS active_employee_count
ORDER BY g.name""",
    ),
    Example(
        questions=[
            "How many departments do we have in total?",
            "How many departments are there?",
        ],
        cypher="""MATCH (d:Department)
RETURN count(d) AS department_count""",
    ),
    Example(
        questions=[
            "Which division is the Engineering department under?",
            "To which division does the Engineering department belong?",
        ],
        note=(
            "User said department — use Division -[:HAS_DEPARTMENT]-> Department. "
            "Do NOT route Engineering to JobFamily for this question."
        ),
        cypher="""MATCH (div:Division)-[:HAS_DEPARTMENT]->(d:Department)
WHERE toLower(d.name) CONTAINS 'engineering'
RETURN div.name AS division_name, d.name AS department_name
ORDER BY div.name, d.name""",
    ),
    Example(
        questions=["Which departments have the highest overtime hours?"],
        cypher=f"""{_DEPT_CURRENT}
MATCH (e)-[:HAS_TIMECARD]->(tc:TimecardSummary)
RETURN d.name AS department_name, round(sum(tc.overtime_hours), 2) AS total_overtime_hours
ORDER BY total_overtime_hours DESC
LIMIT 10""",
    ),
    Example(
        questions=["Which departments have the lowest overtime hours?"],
        cypher=f"""{_DEPT_CURRENT}
MATCH (e)-[:HAS_TIMECARD]->(tc:TimecardSummary)
RETURN d.name AS department_name, round(sum(tc.overtime_hours), 2) AS total_overtime_hours
ORDER BY total_overtime_hours ASC
LIMIT 10""",
    ),
    Example(
        questions=["Which managers have more than <N> direct reports?"],
        cypher="""MATCH (mgr:Employee)<-[:REPORTS_TO]-(a:Assignment)
WHERE a.is_current = true
WITH mgr, count(a) AS direct_report_count
WHERE direct_report_count > <N>
RETURN mgr.employment_id AS manager_employment_id, direct_report_count
ORDER BY direct_report_count DESC
LIMIT 20""",
    ),
    Example(
        questions=["Which job families have the highest promotion rate into management positions?"],
        note="promotion = successive Assignments where prior title is non-management and next is management;\n use Assignment.effective_start_date history — not is_current alone.",
        cypher="""MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment)
      -[:FOR_POSITION]->(pos:Position)
      -[:CLASSIFIED_AS]->(jp:JobProfile)
      <-[:HAS_PROFILE]-(jf:JobFamily)
WITH e, jf, a, jp
ORDER BY e.employment_id, a.effective_start_date
WITH e, jf, collect(toLower(jp.title)) AS titles
WHERE size(titles) >= 2
WITH e, jf, titles[-2] AS prior_title, titles[-1] AS latest_title
WHERE (latest_title CONTAINS 'manager'
    OR latest_title CONTAINS 'director'
    OR latest_title CONTAINS 'supervisor'
    OR latest_title CONTAINS 'head of')
  AND NOT (prior_title CONTAINS 'manager'
    OR prior_title CONTAINS 'director'
    OR prior_title CONTAINS 'supervisor'
    OR prior_title CONTAINS 'head of')
WITH jf.name AS job_family_name, count(DISTINCT e) AS promotions_into_management
RETURN job_family_name, promotions_into_management
ORDER BY promotions_into_management DESC
LIMIT 10""",
    ),
    Example(
        questions=["Which managers have the largest span of control, and how has that changed over the last year?"],
        note="historical span uses REPORTS_TO edge effective_start / effective_end — not only is_current.",
        cypher="""MATCH (mgr:Employee)<-[r_now:REPORTS_TO]-(a_now:Assignment)
WHERE r_now.effective_start <= date()
  AND (r_now.effective_end IS NULL OR date(r_now.effective_end) >= date())
WITH mgr, count(a_now) AS span_now
OPTIONAL MATCH (mgr)<-[r_past:REPORTS_TO]-(a_past:Assignment)
WHERE r_past.effective_start <= date() - duration({years: 1})
  AND (r_past.effective_end IS NULL
       OR date(r_past.effective_end) >= date() - duration({years: 1}))
WITH mgr, span_now, count(a_past) AS span_year_ago
WITH mgr, span_now, span_year_ago, span_now - span_year_ago AS span_delta
RETURN mgr.employment_id AS manager_employment_id,
       span_year_ago,
       span_now,
       span_delta
ORDER BY span_delta DESC, span_now DESC
LIMIT 20""",
    ),
    Example(
        questions=["What is the company gross pay for this month?"],
        cypher="""MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE date(pp.pay_date).year = date().year
  AND date(pp.pay_date).month = date().month
RETURN round(sum(ps.gross_pay), 2) AS total_gross_pay, count(ps) AS employees_paid""",
    ),
    Example(
        questions=["What is the company gross pay for this year?"],
        cypher="""MATCH (ps:PayrollSummary)-[:FOR_PERIOD]->(pp:PayPeriod)
WHERE date(pp.pay_date).year = date().year
RETURN round(sum(ps.gross_pay), 2) AS total_gross_pay, count(ps) AS employees_paid""",
    ),
    Example(
        questions=[
            "How have payroll costs per employee by grade changed year-over-year?",
            "What is payroll cost per employee by grade by year?",
        ],
        note=(
            "payroll cost by grade = PayrollSummary.gross_pay (not CompensationRecord.base_salary).\n"
            "Join Employee → current Assignment → Position → Grade, then HAS_PAYROLL_SUMMARY → PayPeriod.\n"
            "Group by grade + year; cost_per_employee = sum(gross) / count(DISTINCT employees)."
        ),
        cypher="""MATCH (e:Employee)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:GRADED_AT]->(g:Grade)
MATCH (e)-[:HAS_PAYROLL_SUMMARY]->(ps:PayrollSummary)
      -[:FOR_PERIOD]->(pp:PayPeriod)
WITH g.name AS grade_name,
     date(pp.pay_date).year AS pay_year,
     sum(ps.gross_pay) AS total_gross_pay,
     count(DISTINCT e) AS employee_count
WHERE employee_count > 0
RETURN grade_name,
       pay_year,
       round(total_gross_pay, 2) AS total_payroll_cost,
       employee_count,
       round(total_gross_pay / employee_count, 2) AS payroll_cost_per_employee
ORDER BY grade_name, pay_year""",
    ),
    Example(
        questions=["What is the highest pay this year for <JOB_FAMILY> employees?"],
        note="pay/gross → PayrollSummary via HAS_PAYROLL_SUMMARY; never leave PayrollSummary unconnected.",
        cypher=f"""{_JF_CURRENT}
  AND toLower(jf.name) CONTAINS '<job_family_lower>'
MATCH (e)-[:HAS_PAYROLL_SUMMARY]->(ps:PayrollSummary)
      -[:FOR_PERIOD]->(pp:PayPeriod)
WHERE date(pp.pay_date).year = date().year
RETURN round(max(ps.gross_pay), 2) AS highest_pay_this_year""",
    ),
    Example(
        questions=["What is the total gross pay this year for <JOB_FAMILY>?"],
        cypher=f"""{_JF_CURRENT}
  AND toLower(jf.name) CONTAINS '<job_family_lower>'
MATCH (e)-[:HAS_PAYROLL_SUMMARY]->(ps:PayrollSummary)
      -[:FOR_PERIOD]->(pp:PayPeriod)
WHERE date(pp.pay_date).year = date().year
RETURN round(sum(ps.gross_pay), 2) AS total_gross_pay""",
    ),
    Example(
        questions=["What is the average performance rating by job family? (Tier 2)"],
        cypher="""MATCH (e:Employee)-[:REVIEWED_IN]->(pr:PerformanceReview)
MATCH (e)-[:HAS_ASSIGNMENT]->(a:Assignment {is_current: true})
      -[:FOR_POSITION]->(pos:Position)
      -[:CLASSIFIED_AS]->(jp:JobProfile)
      <-[:HAS_PROFILE]-(jf:JobFamily)
WHERE pr.overall_rating IS NOT NULL
RETURN jf.name AS job_family_name, round(avg(pr.overall_rating), 2) AS avg_rating,
       count(pr) AS review_count
ORDER BY avg_rating DESC""",
    ),
    Example(
        questions=["What is the average performance rating by department? (Tier 2)"],
        note="team / department performance → Department via BELONGS_TO, not JobFamily.",
        cypher=f"""{_DEPT_CURRENT}
MATCH (e)-[:REVIEWED_IN]->(pr:PerformanceReview)
WHERE pr.overall_rating IS NOT NULL
RETURN d.name AS department_name, round(avg(pr.overall_rating), 2) AS avg_rating,
       count(pr) AS review_count
ORDER BY avg_rating DESC""",
    ),
    Example(
        questions=["Which pay element contributes the most to gross pay overall?"],
        note="use INCLUDES_ELEMENT.amount on the edge — never invent a PayElement.gross property.",
        cypher="""MATCH (ps:PayrollSummary)-[inc:INCLUDES_ELEMENT]->(pe:PayElement)
RETURN pe.code AS pay_element_code,
       pe.description AS pay_element_description,
       round(sum(inc.amount), 2) AS total_amount
ORDER BY total_amount DESC
LIMIT 10""",
    ),
    Example(
        questions=["How many exception-flagged timecards exist?"],
        note="attendance / exception_flag aggregates — never return employee names.",
        cypher="""MATCH (tc:TimecardSummary)
WHERE tc.exception_flag = true
RETURN count(tc) AS exception_timecard_count""",
    ),
    Example(
        questions=["Where are attendance issues or timecard exceptions concentrated?"],
        note="attendance issues → TimecardSummary.exception_flag = true by department.",
        cypher=f"""{_DEPT_CURRENT}
MATCH (e)-[:HAS_TIMECARD]->(tc:TimecardSummary)
WHERE tc.exception_flag = true
RETURN d.name AS department_name, count(tc) AS exception_timecard_count
ORDER BY exception_timecard_count DESC
LIMIT 15""",
    ),
    Example(
        questions=["Which skills are most common among top-rated employees? (Tier 2)"],
        cypher="""MATCH (e:Employee)-[:REVIEWED_IN]->(pr:PerformanceReview)
WHERE pr.overall_rating >= 4
MATCH (e)-[:HAS_SKILL]->(s:Skill)
RETURN s.skill_name AS skill_name, count(*) AS employee_count
ORDER BY employee_count DESC
LIMIT 15""",
    ),
    Example(
        questions=["What percentage of employees are enrolled in a medical benefit plan? (Tier 2)"],
        cypher="""MATCH (e:Employee)
WITH count(e) AS total_employees
MATCH (e2:Employee)-[:ENROLLED_IN]->(be:BenefitEnrollment)-[:FOR_PLAN]->(bp:BenefitPlan)
WHERE toLower(bp.plan_type) CONTAINS 'medical'
   OR toLower(bp.plan_name) CONTAINS 'medical'
WITH total_employees, count(DISTINCT e2) AS enrolled
RETURN total_employees, enrolled,
       round(100.0 * enrolled / total_employees, 2) AS medical_enrollment_pct""",
    ),
    Example(
        questions=[
            "How many people were rehired after termination?",
            "How many employees got rehired?",
            "How many employees were rehired?",
            "How many people have been rehired?",
        ],
        note=(
            "same Cypher for all four. rehire = Person with 2+ Employee spells via\n"
            " HAS_EMPLOYMENT; prior Terminated, later hire_date after prior.termination_date.\n"
            " Include people even if the rehire spell later ended. NEVER require\n"
            " rehire.termination_date IS NULL. NEVER use Active + termination_date on one Employee.\n"
            " NEVER answer with only WHERE size(employments) > 1 — that counts multi-spell people,\n"
            " not true rehires after termination."
        ),
        cypher=f"""{_REHIRE_BASE}
RETURN count(DISTINCT p) AS rehired_people""",
    ),
    Example(
        questions=["Which employees terminated and were rehired, and in which department did rehiring happen?"],
        note=(
            "same rehire definition as the count question — do NOT filter rehire.termination_date IS NULL.\n"
            " Department from the rehire spell's latest Assignment (prefer is_current, else by effective_end).\n"
            " Return person_id / employment_id only — no names."
        ),
        cypher=f"""{_REHIRE_BASE}
OPTIONAL MATCH (rehire)-[:HAS_ASSIGNMENT]->(a:Assignment)
      -[:FOR_POSITION]->(pos:Position)
      -[:BELONGS_TO]->(d:Department)
WITH p, prior, rehire, a, d
ORDER BY p.person_id, rehire.hire_date,
         a.is_current DESC, a.effective_end_date DESC, a.effective_start_date DESC
WITH p, prior, rehire, collect(d)[0] AS d
RETURN p.person_id AS person_id,
       prior.employment_id AS prior_employment_id,
       prior.termination_date AS termination_date,
       rehire.employment_id AS rehire_employment_id,
       rehire.hire_date AS rehire_date,
       rehire.worker_status AS rehire_status,
       d.name AS rehire_department
ORDER BY rehire.hire_date DESC
LIMIT 50""",
    ),
]


def _render_examples() -> str:
    blocks = [
        "## Example questions → Cypher (copy these patterns)",
        "Near-duplicate questions must produce DIFFERENT Cypher — do not collapse them.",
        "Angle-bracket tokens (<JOB_FAMILY>, <DEPARTMENT>, <N>, <YEAR>, <GRADE>, etc.) are "
        "placeholders standing in for whatever entity or value the real question names. "
        "Substitute the actual value from the user's question (e.g. Engineering, Finance, 50) "
        "— never copy the literal placeholder text into generated Cypher.",
    ]
    for ex in EXAMPLES:
        lines = [f"Q: {q}" for q in ex.questions]
        if ex.note:
            lines.append(f"(Note: {ex.note})")
        lines.append(f"```cypher\n{ex.cypher}\n```")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def load_ontology() -> dict:
    with open(ONTOLOGY_PATH, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def allowed_relationship_types() -> set[str]:
    """Return relationship type names the LLM may use in generated Cypher."""
    ont = load_ontology()
    names: set[str] = set()
    for rel in ont.get("relationships", []):
        # Format: "A -[:TYPE]-> B" or with props
        if "-[:" in rel:
            mid = rel.split("-[:", 1)[1]
            type_name = mid.split("]", 1)[0].split("{", 1)[0].strip()
            if type_name:
                names.add(type_name)
    for rel in SUMMARY_RELATIONSHIPS:
        mid = rel.split("-[:", 1)[1]
        type_name = mid.split("]", 1)[0].split("{", 1)[0].strip()
        if type_name:
            names.add(type_name)
    return names


def build_schema_text() -> str:
    ont = load_ontology()
    lines = ["# HR Analytics Knowledge Graph Schema", ""]

    lines.append("## Node labels and key properties")
    for tier_name, labels in ont["nodes"].items():
        lines.append(f"### {tier_name}")
        for label, props in labels.items():
            lines.append(f"- {label}: {', '.join(props)}")
        lines.append("")

    for summary in ont.get("graph_summaries", []):
        if summary == "TimecardSummary":
            lines.append(
                "- TimecardSummary: timecard_id, employment_id, pay_period_id, "
                "total_hours, overtime_hours, exception_flag"
            )
        elif summary == "PayrollSummary":
            lines.append(
                "- PayrollSummary: summary_id, employment_id, pay_period_id, gross_pay, net_pay"
            )
    lines.append("")

    lines.append("## Relationship types (USE ONLY THESE — do not invent others)")
    for rel in ont["relationships"]:
        lines.append(f"- {rel}")
    for rel in SUMMARY_RELATIONSHIPS:
        lines.append(f"- {rel}")
    lines.append("")

    lines.append("## How to process a question (apply in this order, BEFORE writing Cypher)")
    lines.append(
        "1. Function words: scan the question against the Function-word vocabulary below "
        "to fix the aggregation (count/sum/avg/max/min) or ranking direction (ORDER BY ... DESC/ASC)."
    )
    lines.append(
        "2. Entity words: scan every noun in the question against the Entity vocabulary below "
        "to fix which node labels, relationship patterns, and properties are involved. "
        "Every word that names a node, relationship, or property (directly or via a listed synonym) "
        "MUST resolve to that graph element — do not invent an unrelated join."
    )
    lines.append(
        "3. Connect the matched entities using the Canonical traversal patterns and Rules sections "
        "below — reuse an existing join shape rather than inventing a new one."
    )
    lines.append(
        "4. If a near-identical question exists in the Examples section, mirror its Cypher shape "
        "exactly, substituting only the entity/value the real question names for any placeholder."
    )
    lines.append("")
    lines.append(_render_vocab_table("Function-word vocabulary", FUNCTION_VOCAB))
    lines.append("")
    lines.append(_render_vocab_table("Entity vocabulary (node / relationship / property)", ENTITY_VOCAB))
    lines.append("")

    lines.append("## Canonical traversal patterns")
    for pattern in CANONICAL_PATTERNS:
        lines.append(f"- {pattern}")
    lines.append("")

    lines.append("## Forbidden / incorrect relationship names")
    for name in FORBIDDEN_RELATIONSHIPS:
        lines.append(f"- Do NOT use {name}")
    lines.append("")

    lines.append("## Rules")
    lines.append("- REPORTS_TO is Assignment → manager Employee (not Employee→Employee).")
    lines.append(
        "- REPORTS_TO carries effective_start / effective_end on the relationship. "
        "Current span may use Assignment.is_current = true; "
        "span change over time MUST filter REPORTS_TO by those edge dates "
        "(e.g. as-of today vs date() - duration({years: 1}))."
    )
    lines.append("- Positions link to departments via Position -[:BELONGS_TO]-> Department.")
    lines.append("- Vacant positions use Position.status = 'vacant' (not 'open').")
    lines.append(
        "- Question fidelity: NEVER add filters the user did not ask for "
        "(worker_status, time window, department, top/bottom-N, grade, etc.)."
    )
    lines.append(
        "- 'Active employees' / 'active headcount' / 'active workforce' → "
        "Employee.worker_status = 'Active' AND Assignment.is_current = true."
    )
    lines.append(
        "- DEFAULT headcount: bare 'headcount' / 'employees' / 'workforce' / "
        "'How many employees in <family>' WITHOUT saying 'all', 'total', "
        "'including terminated', or 'active versus inactive' → still use "
        "worker_status = 'Active' AND Assignment.is_current = true. "
        "Do not invent a second counting method."
    )
    lines.append(
        "- Explicit 'total employees' / 'total how many' / 'all employees' / "
        "'including all statuses' / 'including terminated' / 'active and inactive' "
        "combined into one total → do NOT filter worker_status to Active. "
        "Use each employee's latest Assignment (effective_end_date, then "
        "effective_start_date) — never require is_current = true "
        "(inactive employees have no current assignment). "
        "Active + inactive should add up to this total."
    )
    lines.append(
        "- Status mix / 'active and inactive' / 'active versus inactive' / 'by status' / "
        "'workforce mix' → group or break out by Employee.worker_status "
        "(do not filter to Active only). Use each employee's latest Assignment "
        "by effective_end_date (then effective_start_date) — never require "
        "is_current = true for mixed-status questions."
    )
    lines.append(
        "- Real worker_status values are Active, Terminated, On Leave. "
        "Never invent worker_status = 'Inactive'. "
        "'Inactive' alone / 'inactive employees' / 'how many inactive' → "
        "WHERE e.worker_status IN ['Terminated', 'On Leave'] "
        "(or worker_status <> 'Active'). "
        "For a company-wide inactive count, MATCH (e:Employee) with that filter and "
        "RETURN count(e) — do NOT require Assignment.is_current = true "
        "(inactive employees have no current assignment)."
    )
    lines.append(
        "- Terminated / On Leave / inactive employees do NOT have Assignment.is_current = true. "
        "For those statuses, use the latest assignment by effective_end_date "
        "(do NOT filter is_current = true)."
    )
    lines.append(
        "- 'Headcount by department' → count(DISTINCT Employee) where "
        "worker_status = 'Active' on current assignments grouped by Department."
    )
    lines.append(
        "- 'Headcount by job family' → count(DISTINCT Employee) where "
        "worker_status = 'Active' on current assignments grouped by JobFamily."
    )
    lines.append(
        "- Named workforce slices (Engineering, Finance, Operations, Sales, HR, Legal, "
        "Marketing, Product, Data, IT, Admin, Customer Success) map to JobFamily "
        "unless the user explicitly says 'department'."
    )
    lines.append(
        "- '… department' / 'by department' → Department via Position -[:BELONGS_TO]-> Department. "
        "'… job family' or a bare family name → JobFamily via HAS_PROFILE / CLASSIFIED_AS. "
        "Filter with toLower(name) CONTAINS '<token>'. "
        "If the user says 'Engineering department' / 'division … department', use Department "
        "(and Division via HAS_DEPARTMENT) — do NOT treat that as JobFamily."
    )
    lines.append(
        "- Grade names are 'Grade-1' … 'Grade-8' (hyphenated). "
        "For 'grade 8' / 'Grade 8' / 'on grade 8' match with "
        "toLower(g.name) CONTAINS 'grade-8' (never g.name = '8' alone). "
        "List all grades with MATCH (g:Grade) RETURN g.name, g.grade_id, "
        "g.min_salary, g.max_salary."
    )
    lines.append(
        "- Department under a division → "
        "Division -[:HAS_DEPARTMENT]-> Department "
        "(also LegalEntity -[:HAS_DIVISION]-> Division when needed)."
    )
    lines.append(
        "- 'Highest pay' / 'lowest pay' / 'average pay' / 'total pay' / 'gross pay' → "
        "PayrollSummary.gross_pay (MAX / MIN / AVG / SUM) unless the user explicitly "
        "asks for salary or compensation."
    )
    lines.append(
        "- Salary / compensation / base pay / average base salary by grade → "
        "Employee -[:HAS_COMPENSATION]-> CompensationRecord.base_salary with "
        "current Assignment → Position -[:GRADED_AT]-> Grade. "
        "Do not mix CompensationRecord into payroll aggregates unless asked. "
        "Do not use PayrollSummary for base-salary questions."
    )
    lines.append(
        "- Payroll cost / gross pay / cost per employee by grade (incl. year-over-year) → "
        "Employee -[:HAS_PAYROLL_SUMMARY]-> PayrollSummary -[:FOR_PERIOD]-> PayPeriod, "
        "with current Assignment → Position -[:GRADED_AT]-> Grade. "
        "Group by grade and year(pay_date); cost_per_employee = sum(gross_pay) / "
        "count(DISTINCT employees). Do NOT use CompensationRecord.base_salary for payroll cost."
    )
    lines.append(
        "- Org-scoped payroll must connect: Employee -[:HAS_PAYROLL_SUMMARY]-> PayrollSummary "
        "-[:FOR_PERIOD]-> PayPeriod, after traversing Assignment → Position → "
        "Department or JobFamily. Never MATCH PayrollSummary unconnected to Employee "
        "(no Cartesian products)."
    )
    lines.append(
        "- Company-wide payroll totals (no department/job family/employee filter named) → "
        "aggregate PayrollSummary + PayPeriod directly; do NOT add an unnecessary "
        "Employee/Assignment join just to reach PayrollSummary."
    )
    lines.append(
        "- 'More than N' / 'at least N' / 'fewer than N' on a grouped metric → "
        "WITH … count(…) AS metric WHERE metric > N (or >= / <). "
        "Do not use SQL HAVING."
    )
    lines.append(
        "- Promotion / promotion rate / moves into management → compare successive "
        "Assignments for the same Employee ordered by effective_start_date; "
        "a promotion into management is a step where the prior JobProfile.title is "
        "non-management and the next title contains manager/director/supervisor/"
        "'head of'. Aggregate by JobFamily. Do not answer with current headcount alone."
    )
    lines.append(
        "- Rehire / rehired / have been rehired / boomerang / returned after termination → "
        "Person -[:HAS_EMPLOYMENT]-> Employee with multiple spells ordered by hire_date; "
        "prior spell worker_status = 'Terminated' and termination_date set; "
        "next spell hire_date > prior.termination_date. "
        "Count and detail lists MUST use the same definition. "
        "Include rehires even if the later spell was later terminated. "
        "NEVER filter rehire.termination_date IS NULL. "
        "NEVER define rehire as one Employee that is Active with termination_date set. "
        "NEVER count only size(employments) > 1 without Terminated + hire after termination_date."
    )
    lines.append(
        "- Rehire department → latest Assignment on the rehire Employee spell → "
        "Position -[:BELONGS_TO]-> Department (prefer is_current, else by effective dates). "
        "Do not drop rows when there is no current assignment. "
        "Return person_id / employment_id only."
    )
    lines.append(
        "- 'Highest' / 'most' / 'largest' → ORDER BY … DESC. "
        "'Lowest' / 'fewest' / 'smallest' → ORDER BY … ASC."
    )
    lines.append(
        "- 'This month' → year+month on PayPeriod.pay_date. "
        "'This year' → year only. Do not invent a month filter for year questions."
    )
    lines.append("- INCLUDES_ELEMENT connects PayrollSummary to PayElement with amount on the edge.")
    lines.append("- Raw time_punch and payroll_transaction are NOT in the graph — use TimecardSummary and PayrollSummary.")
    lines.append(
        "- Never return person names, emails, phones, or other PII. "
        "For ranked individuals (top managers, top spans, rehire details) return "
        "employment_id / person_id, job title, department, and metrics only. "
        "Do NOT refuse a 'top employees' / 'list managers' style question — answer with IDs."
    )
    lines.append(
        "- Temporal: NEVER write date().truncate('month'). "
        "Use date.truncate('month', date()) or "
        "date(pp.pay_date).year = date().year AND date(pp.pay_date).month = date().month."
    )
    lines.append("- Prefer PayPeriod.pay_date (not end_date) when filtering payroll/time by month.")
    lines.append(
        "- Tier 2 exact enum values (case/format-sensitive — copy exactly, do not guess "
        "hyphenation or casing):\n"
        "  - Goal.status: 'In Progress' | 'Completed' | 'Cancelled' (Title Case, space — "
        "NOT 'in-progress')\n"
        "  - BenefitEnrollment.coverage_tier: 'Employee' | 'Employee+Spouse' | 'Family'\n"
        "  - BenefitPlan.plan_type: 'medical' | 'dental' | 'vision' | 'retirement' | 'life' "
        "(lowercase)"
    )
    lines.append(
        "- 'Rehire' / 'rehired' / 'came back' / 'boomerang' → use the Rehire pattern above "
        "(two Employee records for one Person). Never use employee_type for this — "
        "employee_type only holds FT/PT/Contingent."
    )
    lines.append(
        "- Once a match, person, or event is already established as valid by prior MATCH/WHERE "
        "clauses (e.g. a confirmed rehire), fetch SUPPLEMENTARY details (current department, "
        "current title, etc.) with OPTIONAL MATCH, not a plain MATCH. Not every Active employee "
        "has an Assignment.is_current = true row — a plain MATCH there silently drops otherwise-"
        "valid result rows and undercounts. Use coalesce(d.name, 'Unknown') or similar if the "
        "detail is missing rather than losing the row."
    )
    lines.append("")
    lines.append(_render_examples())
    return "\n".join(lines)


if __name__ == "__main__":
    print(build_schema_text())
