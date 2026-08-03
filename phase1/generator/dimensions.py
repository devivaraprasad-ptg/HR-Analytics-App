from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
from faker import Faker

from phase1.generator.config_loader import GeneratorConfig
from phase1.generator.ids import IdFactory

_SKILL_CATEGORIES: dict[str, str] = {
    "Python": "Technical",
    "SQL": "Technical",
    "Excel": "Technical",
    "Java": "Technical",
    "Data Analysis": "Technical",
    "AWS": "Technical",
    "Cypher": "Technical",
    "Leadership": "Soft",
    "Communication": "Soft",
    "Project Management": "Soft",
    "Negotiation": "Soft",
    "Coaching": "Soft",
    "Sales": "Domain",
    "HR Policy": "Domain",
    "Payroll": "Domain",
    "Compliance": "Domain",
}


@dataclass
class CanonicalData:
    """All canonical (pre-export) dimension tables."""

    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    crosswalk: pd.DataFrame | None = None  # canonical employment -> source ids (internal)


def _scale_count(base_full: int, cfg: GeneratorConfig, floor: int = 1) -> int:
    return max(floor, int(base_full * cfg.employee_count / 90_000))


def generate_dimensions(cfg: GeneratorConfig) -> CanonicalData:
    rng = np.random.default_rng(cfg.seed)
    fake = Faker()
    Faker.seed(cfg.seed)
    ids = IdFactory()
    data = CanonicalData()

    start_date = date.today() - timedelta(days=365 * cfg.years_of_history)
    end_date = date.today()

    # --- Org ---
    n_legal = 4
    legal_entities = []
    for i in range(n_legal):
        legal_entities.append({
            "legal_entity_id": ids.next("LE"),
            "name": fake.company(),
            "country": fake.country_code(),
        })
    df_legal = pd.DataFrame(legal_entities)

    n_div = _scale_count(40, cfg, floor=8)
    divisions = []
    for le in legal_entities:
        per = max(2, n_div // n_legal)
        for _ in range(per):
            divisions.append({
                "division_id": ids.next("DV"),
                "name": fake.bs().title()[:50],
                "legal_entity_id": le["legal_entity_id"],
            })
    df_div = pd.DataFrame(divisions)

    n_loc = _scale_count(150, cfg, floor=10)
    locations = [{
        "location_id": ids.next("LOC"),
        "site_name": fake.city() + " Office",
        "city": fake.city(),
        "region": fake.state_abbr(),
        "country": fake.country_code(),
    } for _ in range(n_loc)]
    df_loc = pd.DataFrame(locations)

    n_dept = _scale_count(800, cfg, floor=25)
    departments = []
    for div in divisions:
        per = max(1, n_dept // len(divisions))
        for _ in range(per):
            departments.append({
                "dept_id": ids.next("DEPT"),
                "name": fake.job()[:40],
                "cost_center": f"CC{rng.integers(1000, 9999)}",
                "division_id": div["division_id"],
                "location_id": rng.choice(df_loc["location_id"]),
            })
    df_dept = pd.DataFrame(departments)

    # --- Jobs ---
    families = ["Engineering", "Finance", "Operations", "Sales", "HR", "Legal",
                "Marketing", "Customer Success", "Product", "Data", "IT", "Admin"]
    n_fam = min(len(families), _scale_count(40, cfg, floor=8))
    job_families = [{
        "job_family_id": ids.next("JF"),
        "name": families[i],
    } for i in range(n_fam)]
    df_jf = pd.DataFrame(job_families)

    titles = [
        "Analyst", "Senior Analyst", "Manager", "Director", "Engineer",
        "Senior Engineer", "Specialist", "Coordinator", "Administrator",
        "Consultant", "Associate", "Lead", "Supervisor", "VP",
    ]
    n_profiles = _scale_count(500, cfg, floor=20)
    job_profiles = []
    for _ in range(n_profiles):
        fam = rng.choice(job_families)
        prefix = rng.choice(["Senior ", "Junior ", "Principal ", ""])
        title = f"{prefix}{rng.choice(titles)}"
        job_profiles.append({
            "job_code": ids.next("JC"),
            "title": title,
            "flsa_status": rng.choice(["exempt", "non-exempt"]),
            "job_family_id": fam["job_family_id"],
        })
    df_jp = pd.DataFrame(job_profiles)

    n_grades = _scale_count(25, cfg, floor=8)
    grades = []
    for i in range(n_grades):
        mn = 40_000 + i * 8_000
        grades.append({
            "grade_id": ids.next("GR"),
            "name": f"Grade-{i + 1}",
            "min_salary": float(mn),
            "max_salary": float(mn + 25_000),
        })
    df_grade = pd.DataFrame(grades)

    n_positions = _scale_count(60_000, cfg, floor=cfg.employee_count)
    positions = []
    for _ in range(n_positions):
        dept = rng.choice(departments)
        jp = rng.choice(job_profiles)
        gr = rng.choice(grades)
        positions.append({
            "position_id": ids.next("POS"),
            "status": rng.choice(["filled", "filled", "filled", "vacant", "budgeted"]),
            "dept_id": dept["dept_id"],
            "job_code": jp["job_code"],
            "grade_id": gr["grade_id"],
        })
    df_pos = pd.DataFrame(positions)

    # --- Pay calendar ---
    pay_groups = []
    for i, country in enumerate(["US", "US", "US", "CA", "UK"][: max(3, _scale_count(10, cfg, floor=3))]):
        pay_groups.append({
            "paygroup_id": ids.next("PG"),
            "name": f"PayGroup-{country}-{i + 1}",
            "pay_frequency": cfg.pay_frequency,
            "country": country,
        })
    df_pg = pd.DataFrame(pay_groups)

    pay_periods = []
    period_days = {"weekly": 7, "biweekly": 14, "monthly": 30}[cfg.pay_frequency]
    cursor = start_date
    period_idx = 0
    while cursor < end_date and period_idx < cfg.total_pay_periods:
        pg = pay_groups[period_idx % len(pay_groups)]
        pstart = cursor
        pend = cursor + timedelta(days=period_days - 1)
        pay_date = pend + timedelta(days=5)
        pay_periods.append({
            "pay_period_id": ids.next("PP"),
            "paygroup_id": pg["paygroup_id"],
            "start_date": pstart.isoformat(),
            "end_date": pend.isoformat(),
            "pay_date": pay_date.isoformat(),
        })
        cursor = pend + timedelta(days=1)
        period_idx += 1
    df_pp = pd.DataFrame(pay_periods)

    elements = [
        ("BASE", "Base Salary", "earning", True),
        ("OT", "Overtime", "earning", True),
        ("BONUS", "Bonus", "earning", True),
        ("FED_TAX", "Federal Tax", "tax", False),
        ("STATE_TAX", "State Tax", "tax", False),
        ("401K", "401K Deduction", "deduction", False),
        ("HEALTH", "Health Premium", "deduction", False),
        ("DENTAL", "Dental Premium", "deduction", False),
        ("COMM", "Commission", "earning", True),
        ("EQUITY", "Equity Grant", "earning", True),
    ]
    pay_elements = [{
        "pay_element_code": code,
        "description": desc,
        "category": cat,
        "taxable_flag": taxable,
    } for code, desc, cat, taxable in elements]
    df_pe = pd.DataFrame(pay_elements)

    # --- People ---
    n_persons = int(cfg.employee_count * 1.02)
    persons = []
    for _ in range(n_persons):
        persons.append({
            "person_id": ids.next("P"),
            "gender_category": rng.choice(["M", "F", "NB", "U"]),
            "birth_year_bucket": str(rng.integers(1955, 2000)),
        })
    df_person = pd.DataFrame(persons)

    employees = []
    emp_to_person: list[str] = []
    n_employments = int(cfg.employee_count * (1 + cfg.rehire_rate))
    person_pool = list(df_person["person_id"])
    rng.shuffle(person_pool)

    for i in range(n_employments):
        if i < cfg.employee_count:
            pid = person_pool[i % len(person_pool)]
        else:
            pid = rng.choice(person_pool[: cfg.employee_count])  # rehire
        hire = start_date + timedelta(days=int(rng.integers(0, 365 * cfg.years_of_history - 30)))
        term = None
        worker_status = "Active"
        if rng.random() < 0.08:
            term = (hire + timedelta(days=int(rng.integers(60, 365 * cfg.years_of_history)))).isoformat()
            worker_status = "Terminated"
        elif rng.random() < 0.03:
            worker_status = "On Leave"
        employees.append({
            "employment_id": ids.next("E"),
            "person_id": pid,
            "hire_date": hire.isoformat(),
            "termination_date": term,
            "employee_type": rng.choice(["FT", "FT", "FT", "PT", "Contingent"]),
            "worker_status": worker_status,
            "paygroup_id": rng.choice(df_pg["paygroup_id"]),
        })
        emp_to_person.append(pid)
    df_emp = pd.DataFrame(employees)

    # Assignments (2-3 per employee, effective-dated)
    assignments = []
    filled_positions = df_pos[df_pos["status"] == "filled"]["position_id"].tolist()
    manager_pool = list(df_emp["employment_id"])

    for _, emp in df_emp.iterrows():
        n_assign = rng.integers(cfg.assignments_per_employee_min, cfg.assignments_per_employee_max + 1)
        cursor_d = date.fromisoformat(emp["hire_date"])
        term_raw = emp["termination_date"]
        term_d = date.fromisoformat(term_raw) if pd.notna(term_raw) and term_raw else end_date
        for j in range(n_assign):
            duration = max(30, int((term_d - cursor_d).days // max(1, n_assign - j)))
            eff_end = min(cursor_d + timedelta(days=duration), term_d)
            is_current = j == n_assign - 1 and emp["worker_status"] == "Active"
            if is_current:
                eff_end = term_d
            pos_id = rng.choice(filled_positions) if filled_positions else rng.choice(df_pos["position_id"])
            mgr = rng.choice(manager_pool)
            while mgr == emp["employment_id"]:
                mgr = rng.choice(manager_pool)
            assignments.append({
                "assignment_id": ids.next("A"),
                "employment_id": emp["employment_id"],
                "position_id": pos_id,
                "manager_employment_id": mgr,
                "effective_start_date": cursor_d.isoformat(),
                "effective_end_date": eff_end.isoformat(),
                "is_current": is_current,
            })
            cursor_d = eff_end + timedelta(days=1)
            if cursor_d >= term_d:
                break
    df_assign = pd.DataFrame(assignments)

    # Compensation
    compensations = []
    for _, emp in df_emp.iterrows():
        n_comp = rng.integers(1, 4)
        cursor_d = date.fromisoformat(emp["hire_date"])
        base = float(rng.integers(45_000, 180_000))
        for _ in range(n_comp):
            compensations.append({
                "comp_id": ids.next("C"),
                "employment_id": emp["employment_id"],
                "effective_date": cursor_d.isoformat(),
                "base_salary": base,
                "currency": "USD",
                "comp_type": "base",
            })
            base *= 1.0 + rng.uniform(0.02, 0.12)
            cursor_d += timedelta(days=int(rng.integers(180, 400)))
    df_comp = pd.DataFrame(compensations)

    # Schedule (one per active employee)
    schedules = []
    active_emps = df_emp[df_emp["worker_status"] == "Active"]
    for _, emp in active_emps.iterrows():
        schedules.append({
            "schedule_id": ids.next("SCH"),
            "employment_id": emp["employment_id"],
            "pattern_name": rng.choice(["Standard 40h", "Flex 37.5h", "Shift A", "Shift B"]),
            "expected_weekly_hours": float(rng.choice([37.5, 40.0, 35.0])),
        })
    df_sched = pd.DataFrame(schedules)

    # Absence
    leave_types = ["PTO", "Sick", "FMLA", "Unpaid"]
    absences = []
    for _, emp in df_emp.iterrows():
        if rng.random() < 0.3:
            continue
        n_leave = rng.integers(1, 4)
        for _ in range(n_leave):
            ls = date.fromisoformat(emp["hire_date"]) + timedelta(days=int(rng.integers(30, 600)))
            absences.append({
                "leave_id": ids.next("LV"),
                "employment_id": emp["employment_id"],
                "leave_type": rng.choice(leave_types),
                "start_date": ls.isoformat(),
                "end_date": (ls + timedelta(days=int(rng.integers(1, 10)))).isoformat(),
                "status": rng.choice(["Approved", "Pending", "Denied"]),
                "hours": float(rng.integers(4, 40)),
            })
    df_absence = pd.DataFrame(absences)

    # Tier 2
    reviews = []
    for _, emp in df_emp.iterrows():
        n_rev = rng.integers(1, 3)
        for _ in range(n_rev):
            reviews.append({
                "review_id": ids.next("RV"),
                "employment_id": emp["employment_id"],
                "review_date": (start_date + timedelta(days=int(rng.integers(90, 700)))).isoformat(),
                "overall_rating": int(rng.integers(1, 6)),
                "review_text": fake.paragraph(nb_sentences=4),
            })
    df_review = pd.DataFrame(reviews)

    goals = []
    for _, emp in active_emps.iterrows():
        if rng.random() < 0.6:
            goals.append({
                "goal_id": ids.next("G"),
                "employment_id": emp["employment_id"],
                "description": fake.sentence(nb_words=8),
                "status": rng.choice(["In Progress", "Completed", "Cancelled"]),
            })
    df_goal = pd.DataFrame(goals)

    skill_names = [
        "Python", "SQL", "Leadership", "Communication", "Project Management",
        "Excel", "Java", "Sales", "Negotiation", "Data Analysis", "AWS",
        "Cypher", "HR Policy", "Payroll", "Compliance", "Coaching",
    ]
    n_skills = min(_scale_count(150, cfg, floor=15), len(skill_names) * 3)
    skills = []
    for i in range(n_skills):
        base_name = skill_names[i % len(skill_names)]
        level_suffix = f" L{(i // len(skill_names)) + 1}" if i >= len(skill_names) else ""
        skills.append({
            "skill_id": ids.next("SK"),
            "skill_name": base_name + level_suffix,
            "category": _SKILL_CATEGORIES[base_name],
        })
    df_skill = pd.DataFrame(skills)

    emp_skills = []
    for _, emp in active_emps.iterrows():
        n = rng.integers(2, 8)
        for sk in rng.choice(df_skill["skill_id"], size=min(n, len(df_skill)), replace=False):
            emp_skills.append({
                "employment_id": emp["employment_id"],
                "skill_id": sk,
                "proficiency": rng.choice(["Beginner", "Intermediate", "Advanced", "Expert"]),
            })
    df_emp_skill = pd.DataFrame(emp_skills)

    plans = [
        ("Medical PPO", "medical"), ("Medical HMO", "medical"), ("Dental Basic", "dental"),
        ("Vision", "vision"), ("401k", "retirement"), ("Life Insurance", "life"),
    ]
    benefit_plans = [{
        "plan_id": ids.next("BP"),
        "plan_name": name,
        "plan_type": ptype,
    } for name, ptype in plans]
    df_bplan = pd.DataFrame(benefit_plans)

    enrollments = []
    for _, emp in active_emps.iterrows():
        if rng.random() < 0.85:
            plan = rng.choice(benefit_plans)
            enrollments.append({
                "enrollment_id": ids.next("BE"),
                "employment_id": emp["employment_id"],
                "plan_id": plan["plan_id"],
                "effective_date": emp["hire_date"],
                "coverage_tier": rng.choice(["Employee", "Employee+Spouse", "Family"]),
            })
    df_benroll = pd.DataFrame(enrollments)

    data.tables = {
        "legal_entity": df_legal,
        "division": df_div,
        "location": df_loc,
        "department": df_dept,
        "job_family": df_jf,
        "job_profile": df_jp,
        "grade": df_grade,
        "position": df_pos,
        "pay_group": df_pg,
        "pay_period": df_pp,
        "pay_element": df_pe,
        "person": df_person,
        "employee": df_emp,
        "assignment": df_assign,
        "compensation": df_comp,
        "schedule": df_sched,
        "absence_request": df_absence,
        "performance_review": df_review,
        "goal": df_goal,
        "skill": df_skill,
        "employee_skill": df_emp_skill,
        "benefit_plan": df_bplan,
        "benefit_enrollment": df_benroll,
    }
    return data
