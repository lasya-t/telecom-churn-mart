# telecom-churn-mart

A churn feature mart for a mobile carrier, built in DuckDB SQL, with **point-in-time correctness** as the
main concern. Each row is a subscriber at a monthly snapshot. Its features use only what was known before
that date, and its label looks 30 days ahead. The repo also builds the shortcut version people often make,
and shows how its great notebook score falls apart once it meets production data.

## Data

Synthetic operational tables for 5,000 postpaid subscribers in 2024:

| Table | Rows |
|---|---|
| subscribers | 5,000 |
| weekly usage | 255,475 |
| support tickets | 4,626 |
| bills and payment dates | 58,061 |
| plan changes | 278 |
| churn events (port-outs) | 433 |

Churn is preceded by warning signs that start 25–75 days earlier: usage halves, tickets pile up and go
unresolved, payments run late, and plans get downgraded. Some unhappy customers stay, and about 3% leave
without warning. Leavers also make a cancellation call a few days before they go. That's a **consequence** of
leaving, not a cause.

## The mart (`sql/`)

- **`10_snapshots.sql`**: one row per active subscriber on the 1st of each month from March to December
  (March gives every snapshot 8 weeks of history). The label is `churn_30d`: a port-out within the next 30
  days.
- **`20_features_point_in_time.sql`**: every join is bounded by `< snapshot_date`. Features: usage in the
  last 4 weeks vs the 4 before, tickets in the last 30 days, unresolved tickets in the last 60 days, bills
  late in the last 3 months, downgrades in the last 60 days, tenure, plan and region.
  A bill that was due before the snapshot but unpaid at that moment counts as late. *When* it was finally paid
  is future information, so it isn't used.
- **`21_features_naive.sql`**: the shortcut. One row per customer, label "churned in 2024", and features
  computed up to each customer's last activity. For leavers, that's the moment just before they left.

## Results (`PYTHONPATH=src python -m churnmart`)

48,062 snapshot rows, 407 positives (0.85%). The point-in-time model trains on March–August and is tested
on September–December.

| Setup | AUC | Avg precision | Churners caught in the top 2% |
|---|---|---|---|
| naive customer table, random split (what the notebook shows) | **1.000** | 1.000 | 30 / 133* |
| same model on point-in-time snapshots (what production sees) | **0.556** | 0.120 | 21 / 179 |
| naive table without the cancellation-call feature, random split | 0.872 | 0.752 | 29 / 133* |
| same model on point-in-time snapshots | 0.829 | 0.151 | 44 / 179 |
| **point-in-time mart** | **0.816** | **0.252** | **112 / 179** |

\* The naive test set has 1,500 customers, so its top 2% holds only 30 rows. Its average precision is also on
a different base rate (annual churn instead of 30-day), so the notebook rows aren't comparable to the others.

- **The cancellation call is a perfect leak.** Counted "ever", it marks exactly the customers who left, so
  the notebook shows AUC 1.0. In production that call happens after the decision to leave is made, so the
  model is near random (0.556).
- **Without it, the leak is quieter but still costly.** AUC looks fine (0.829), but the model learned what
  customers look like *as they leave*, not weeks before. It catches 44 churners in the top 2%, while the
  point-in-time model catches 112. AUC hides this, and the top of the list is what a retention team works
  through.

## Checking that it's really point-in-time

`churnmart.audit` scrambles every source row dated on or after a snapshot (new usage values, extra tickets,
different payment dates, extra plan changes), rebuilds the marts, and compares that snapshot's features:

```
point-in-time mart:            none changed
with the usage bound dropped:  ['gb_last_4w', 'usage_ratio']
```

The second line comes from removing a single `AND u.week_start < sn.snapshot_date`. It's an easy mistake to
make, and this check finds it while code review might not. The test suite runs both checks.

## A bug along the way

Results first changed from run to run, even with a fixed seed: production AUC came out 0.556 once and 0.725
the next time. DuckDB returns `GROUP BY` results in no particular order, so the seeded "random" split picked
different customers each time. Sorting before splitting fixed it.

## Run

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m churnmart     # ~40 s
pytest -q
```
