"""Raw operational tables for 5,000 postpaid subscribers over 2024: usage, tickets, payments, plan changes, churn.

Churn is driven by things that happen *before* it (falling usage, unresolved tickets, late payments, a recent
downgrade). Some events also happen *because* the customer is leaving (a port-out request, a final bill, a
cancellation ticket), and those are the ones a careless mart leaks.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

START, END = pd.Timestamp("2024-01-01"), pd.Timestamp("2024-12-31")


def make_sources(n: int = 5000, seed: int = 0) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    days = pd.date_range(START, END, freq="D")
    subs = pd.DataFrame({
        "sub_id": np.arange(n),
        "activated_on": START - pd.to_timedelta(rng.integers(30, 1500, n), unit="D"),
        "plan": rng.choice(["Basic", "Plus", "Unlimited"], n, p=[0.3, 0.4, 0.3]),
        "region": rng.choice(["East", "South", "North", "West"], n),
    })
    risk = rng.normal(0, 1, n)  # hidden propensity to become unhappy
    usage, tickets, payments, plan_changes, churn = [], [], [], [], []
    for s in range(n):
        base = rng.lognormal(1.2, 0.5)  # GB per day
        trouble_start = None
        if rng.random() < 0.10 + 0.08 * (risk[s] > 1):
            trouble_start = START + pd.Timedelta(days=int(rng.integers(20, 330)))
        churn_day = None
        if trouble_start is not None:
            churn_day = trouble_start + pd.Timedelta(days=int(rng.integers(25, 75)))
            if churn_day > END or rng.random() < 0.35:  # some unhappy customers stay
                churn_day = None
        elif rng.random() < 0.03:
            churn_day = START + pd.Timedelta(days=int(rng.integers(30, 360)))  # sudden churn, no warning
        last = churn_day or END
        for d in pd.date_range(START, last, freq="7D"):  # weekly usage rollups
            fade = 0.5 if trouble_start is not None and d >= trouble_start else 1.0
            usage.append((s, d, round(base * 7 * fade * rng.lognormal(0, 0.2), 2)))
        if trouble_start is not None:
            for _ in range(rng.poisson(2.5)):
                t = trouble_start + pd.Timedelta(days=int(rng.integers(0, 40)))
                if t <= last:
                    tickets.append((s, t, rng.choice(["coverage", "billing", "device"]), bool(rng.random() < 0.4)))
            if rng.random() < 0.5:
                plan_changes.append((s, trouble_start + pd.Timedelta(days=int(rng.integers(0, 20))), "downgrade"))
        for _ in range(rng.poisson(0.6)):  # background tickets anyone can have
            t = START + pd.Timedelta(days=int(rng.integers(0, 365)))
            if t <= last:
                tickets.append((s, t, rng.choice(["coverage", "billing", "device"]), True))
        for m in pd.date_range(START, last, freq="MS"):
            late_p = 0.35 if trouble_start is not None and m >= trouble_start else 0.04
            paid = m + pd.Timedelta(days=int(rng.integers(20, 45)) if rng.random() < late_p else int(rng.integers(0, 10)))
            payments.append((s, m, paid))
        if churn_day is not None:
            # consequences of leaving, all dated shortly BEFORE the churn date
            tickets.append((s, churn_day - pd.Timedelta(days=int(rng.integers(1, 5))), "cancellation", True))
            churn.append((s, churn_day, "port_out"))
    return {
        "subscribers": subs,
        "usage_weekly": pd.DataFrame(usage, columns=["sub_id", "week_start", "data_gb"]),
        "tickets": pd.DataFrame(tickets, columns=["sub_id", "opened_at", "category", "resolved"]),
        "payments": pd.DataFrame(payments, columns=["sub_id", "bill_month", "paid_at"]),
        "plan_changes": pd.DataFrame(plan_changes, columns=["sub_id", "changed_at", "change"]),
        "churn_events": pd.DataFrame(churn, columns=["sub_id", "churned_at", "reason"]),
    }
