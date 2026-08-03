from __future__ import annotations

from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from phase1.generator.config_loader import GeneratorConfig


def generate_facts_pandas(
    cfg: GeneratorConfig,
    employees: pd.DataFrame,
    pay_periods: pd.DataFrame,
    pay_elements: pd.DataFrame,
    emp_paygroup: pd.Series | None = None,
) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(cfg.seed + 1)
    start_date = date.today() - timedelta(days=365 * cfg.years_of_history)
    end_date = date.today()

    active = employees[employees["worker_status"].isin(["Active", "On Leave", "Terminated"])]
    emp_ids = active["employment_id"].tolist()
    pg_map = dict(zip(employees["employment_id"], employees["paygroup_id"]))

    # Time punches
    punches = []
    punch_id = 0
    days = (end_date - start_date).days
    for eid in emp_ids:
        for d in range(0, days, 1):
            day = start_date + timedelta(days=d)
            if day.weekday() >= 5:
                continue
            if rng.random() < 0.05:
                continue
            for punch_type, hour in [("IN", 8), ("OUT", 17)]:
                punch_id += 1
                exc = "LATE" if punch_type == "IN" and rng.random() < 0.07 else ""
                punches.append({
                    "punch_id": f"PCH{punch_id:010d}",
                    "employment_id": eid,
                    "punch_timestamp": datetime.combine(day, datetime.min.time().replace(hour=hour)).isoformat(),
                    "punch_type": punch_type,
                    "exception_code": exc,
                    "punch_date": day.isoformat(),
                })
    df_punch = pd.DataFrame(punches)

    # Payroll transactions
    earning_codes = pay_elements[pay_elements["category"] == "earning"]["pay_element_code"].tolist()
    deduct_codes = pay_elements[pay_elements["category"].isin(["deduction", "tax"])]["pay_element_code"].tolist()
    transactions = []
    tid = 0
    for _, period in pay_periods.iterrows():
        pg = period["paygroup_id"]
        period_emps = [e for e in emp_ids if pg_map.get(e) == pg]
        for eid in period_emps:
            base_amt = float(rng.integers(2000, 8000))
            codes_amounts = [(earning_codes[0], base_amt)]
            if rng.random() < 0.2:
                codes_amounts.append(("OT", base_amt * 0.15))
            for code in deduct_codes[:3]:
                codes_amounts.append((code, -base_amt * rng.uniform(0.05, 0.15)))
            for code, amount in codes_amounts:
                tid += 1
                transactions.append({
                    "transaction_id": f"TXN{tid:010d}",
                    "employment_id": eid,
                    "pay_period_id": period["pay_period_id"],
                    "pay_element_code": code,
                    "amount": round(amount, 2),
                })
    df_txn = pd.DataFrame(transactions)
    return {"time_punch": df_punch, "payroll_transaction": df_txn}
