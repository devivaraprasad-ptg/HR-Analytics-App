export type HealthResponse = {
  status: string;
  neo4j: boolean;
  bedrock_configured: boolean;
  tier2_available: boolean;
  reviews_search_available: boolean;
};

export type CatalogResponse = {
  overview_kpis: Array<{ id: string; label: string; description: string; aliases: string[] }>;
  suggested_questions: string[];
  tier2_questions: string[];
  rules: { payroll_note?: string; refuse_topics?: string[] };
  tier2_available: boolean;
  reviews_search_available: boolean;
};

export type OverviewResponse = {
  active_headcount: number | null;
  vacancies_summary: {
    total_vacant: number | null;
    top_department: string | null;
    top_department_vacancies: number | null;
  };
  managers_over_span: number | null;
  managers_zero_reports: number | null;
  span_threshold?: number;
  salary_by_grade: Array<{
    grade_id: string;
    grade_name: string;
    avg_base_salary: number;
    employee_count: number;
  }>;
  pay_period_coverage: Array<{
    pay_period_id: string;
    paygroup_id: string;
    pay_date: string;
    employees_with_payroll: number;
  }>;
  overtime_top_departments: Array<{
    department_id: string;
    department_name: string;
    total_overtime_hours: number;
  }>;
  timecard_exceptions: number | null;
  payroll_note: string;
};

export type PeriodDriver = {
  id: string;
  label: string;
  current: number;
  prior: number;
  delta: number;
};

export type PeriodDriversResponse = {
  period: string;
  prior_period: string;
  paygroup_id: string | null;
  drivers: PeriodDriver[];
  by_paygroup: Array<{
    paygroup_id: string;
    total_gross_pay: number;
    employees_paid: number;
    share_pct: number;
  }>;
  top_pay_elements: Array<{
    code: string | null;
    description: string | null;
    category: string | null;
    total_amount: number;
  }>;
  coverage: {
    active_headcount: number | null;
    people_paid: number;
    gap: number;
  };
};

export type AskResponse = {
  question: string;
  answer: string;
  cypher: string;
  rows?: Array<Record<string, unknown>>;
  rows_returned: number;
  rows_preview_limit?: number;
  latency_ms: number;
  refused?: boolean;
  error?: boolean;
  source?: string;
  retried?: boolean;
  route?: { cypher_key?: string; reason?: string };
  match?: string;
  score?: number;
  resolved_metric?: string | null;
  suggestions?: string[];
  refuse_kind?: string;
};

export type ReviewSearchResponse = {
  available: boolean;
  results: Array<Record<string, unknown>>;
  reason?: string;
  error?: string;
  query?: string;
};

export type PeriodPreset = "3m" | "6m" | "12m" | "all";

/** @deprecated Prefer PeriodPreset / PeriodSelection */
export type PeriodRange = PeriodPreset | "custom";

export type PeriodSelection =
  | { mode: "preset"; range: PeriodPreset }
  | { mode: "custom"; start: string; end: string };

export type AvailablePeriodsResponse = {
  periods: string[];
  min: string | null;
  max: string | null;
  count: number;
};


export type RiskSignalHotspot = {
  department_id?: string | null;
  department_name: string;
  overtime_hours?: number;
  exception_count?: number;
  share_pct?: number;
  vacant_positions?: number | null;
};

export type RiskSignalBlock = {
  label: string;
  metric: string;
  hotspots: RiskSignalHotspot[];
  why: string[];
  consequences: string[];
  cta?: { to: string; label: string };
};

export type InsightsResponse = {
  range: PeriodRange;
  months: number;
  filters: {
    paygroups: string[];
    job_families: Array<{ id: string; name: string }>;
  };
  series: {
    payroll_and_time: Array<{
      period: string;
      year: number;
      month: number;
      employees_paid?: number;
      total_gross_pay?: number;
      total_net_pay?: number;
      overtime_hours?: number;
      exception_count?: number;
      avg_hours?: number;
    }>;
    workforce_moves: Array<{
      period: string;
      year: number;
      month: number;
      hires?: number;
      terminations?: number;
    }>;
  };
  series_by_paygroup: Record<
    string,
    Array<{
      period: string;
      year: number;
      month: number;
      employees_paid?: number;
      total_gross_pay?: number;
      total_net_pay?: number;
      overtime_hours?: number;
      exception_count?: number;
      avg_hours?: number;
    }>
  >;
  series_by_job_family: Record<
    string,
    Array<{
      period: string;
      year: number;
      month: number;
      hires?: number;
      terminations?: number;
    }>
  >;
  breakdowns: {
    overtime_by_department: Array<{
      department_id: string;
      department_name: string;
      overtime_hours: number;
    }>;
    exceptions_by_department?: Array<{
      department_id: string;
      department_name: string;
      exception_count: number;
    }>;
    salary_by_grade: Array<{
      grade_name: string;
      avg_base_salary: number;
      employee_count: number;
    }>;
  };
  risk_signals?: {
    capacity: RiskSignalBlock;
    compliance: RiskSignalBlock;
  };
  highlights: {
    latest_period?: string;
    employees_paid?: number;
    employees_paid_avg?: number | null;
    employees_paid_delta?: number | null;
    overtime_hours?: number;
    overtime_hours_avg?: number | null;
    overtime_hours_delta?: number | null;
    exception_count?: number;
    exception_count_avg?: number | null;
    exception_count_delta?: number | null;
    total_gross_pay?: number;
    total_gross_pay_avg?: number | null;
    total_gross_pay_delta?: number | null;
    comparison_label?: string;
  };
  window?: {
    start_period?: string | null;
    end_period?: string | null;
    point_count?: number;
  };
  payroll_note: string;
};
