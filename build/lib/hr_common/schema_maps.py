"""HR Bronze column renames — canonical to hr_-prefixed (single source of truth)."""

from __future__ import annotations

HR_BRONZE_RENAMES: dict[str, dict[str, str]] = {
    "legal_entity": {"legal_entity_id": "hr_legal_entity_id"},
    "division": {"division_id": "hr_division_id", "legal_entity_id": "hr_legal_entity_id"},
    "location": {"location_id": "hr_location_id"},
    "department": {
        "dept_id": "hr_dept_id",
        "division_id": "hr_division_id",
        "location_id": "hr_location_id",
    },
    "job_family": {"job_family_id": "hr_job_family_id"},
    "job_profile": {"job_code": "hr_job_code", "job_family_id": "hr_job_family_id"},
    "grade": {"grade_id": "hr_grade_id"},
    "position": {
        "position_id": "hr_position_id",
        "dept_id": "hr_dept_id",
        "job_code": "hr_job_code",
        "grade_id": "hr_grade_id",
    },
    "person": {"person_id": "hr_person_id"},
    "employee": {
        "employment_id": "hr_employment_id",
        "person_id": "hr_person_id",
        "paygroup_id": "hr_paygroup_id",
    },
    "assignment": {
        "assignment_id": "hr_assignment_id",
        "employment_id": "hr_employment_id",
        "position_id": "hr_position_id",
        "manager_employment_id": "hr_manager_employment_id",
    },
    "compensation": {"comp_id": "hr_comp_id", "employment_id": "hr_employment_id"},
    "pay_group": {"paygroup_id": "hr_paygroup_id"},
    "pay_period": {"pay_period_id": "hr_pay_period_id", "paygroup_id": "hr_paygroup_id"},
    "pay_element": {"pay_element_code": "hr_pay_element_code"},
    "schedule": {"schedule_id": "hr_schedule_id", "employment_id": "hr_employment_id"},
    "absence_request": {"leave_id": "hr_leave_id", "employment_id": "hr_employment_id"},
    "performance_review": {"review_id": "hr_review_id", "employment_id": "hr_employment_id"},
    "goal": {"goal_id": "hr_goal_id", "employment_id": "hr_employment_id"},
    "skill": {"skill_id": "hr_skill_id"},
    "employee_skill": {"employment_id": "hr_employment_id", "skill_id": "hr_skill_id"},
    "benefit_plan": {"plan_id": "hr_plan_id"},
    "benefit_enrollment": {
        "enrollment_id": "hr_enrollment_id",
        "employment_id": "hr_employment_id",
        "plan_id": "hr_plan_id",
    },
}

HR_DIMENSION_TABLES = list(HR_BRONZE_RENAMES.keys())

EMPLOYMENT_BRONZE_COLUMNS = frozenset({
    "hr_employment_id",
    "hr_manager_employment_id",
})


def bronze_to_canonical_columns(table: str) -> dict[str, str]:
    """Map bronze column name -> canonical column name."""
    return {bronze: canon for canon, bronze in HR_BRONZE_RENAMES.get(table, {}).items()}
