"""Train on earlier snapshots, test on later ones, with features from either mart."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

FEATURES = ["tenure_days", "gb_last_4w", "gb_prev_4w", "usage_ratio", "tickets_30d", "unresolved_60d",
            "late_bills_3m", "downgrades_60d", "plan", "region"]
SPLIT = pd.Timestamp("2024-09-01")


def frame(con, mart: str, extra: list[str] | None = None) -> pd.DataFrame:
    cols = ", ".join(f"f.{c}" for c in FEATURES + (extra or []))
    return con.sql(f"""SELECT f.sub_id, f.snapshot_date, {cols}, l.churn_30d
                       FROM {mart} f JOIN labels l USING (sub_id, snapshot_date)
                       ORDER BY f.sub_id, f.snapshot_date""").df()  # fixed order: DuckDB may return any


def _xy(df: pd.DataFrame, cols: list[str]):
    X = df[cols].copy()
    for c in ("plan", "region"):
        if c in X:
            X[c] = X[c].astype("category")
    return X, df.churn_30d.astype(int).to_numpy()


def fit(train: pd.DataFrame, cols: list[str]):
    X, y = _xy(train, cols)
    return HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, categorical_features="from_dtype",
                                          random_state=0).fit(X, y)


def score(model, test: pd.DataFrame, cols: list[str], top_share: float = 0.02) -> dict:
    X, y = _xy(test, cols)
    p = model.predict_proba(X)[:, 1]
    k = max(1, int(len(p) * top_share))
    top = np.argsort(-p)[:k]
    return {"auc": round(roc_auc_score(y, p), 3), "avg_precision": round(average_precision_score(y, p), 3),
            f"churners_caught_in_top_{int(top_share * 100)}%": f"{int(y[top].sum())}/{int(y.sum())}"}


def experiment(con, seed: int = 0) -> list[dict]:
    pit = frame(con, "features_pit", ["cancellation_tickets"])
    naive = con.sql("SELECT *, churned_in_2024 AS churn_30d FROM features_naive ORDER BY sub_id").df()
    rng = np.random.default_rng(seed)
    in_train = rng.random(len(naive)) < 0.7  # the notebook's random split
    pit_train, pit_test = pit[pit.snapshot_date < SPLIT], pit[pit.snapshot_date >= SPLIT]
    leaky = FEATURES + ["cancellation_tickets"]
    rows = []
    m = fit(naive[in_train], leaky)
    rows.append({"setup": "naive customer table, random split (what the notebook shows)",
                 **score(m, naive[~in_train], leaky)})
    rows.append({"setup": "  same model, scored on point-in-time snapshots Sep-Dec (what production sees)",
                 **score(m, pit_test, leaky)})
    m2 = fit(naive[in_train], FEATURES)
    rows.append({"setup": "naive customer table without the cancellation ticket, random split",
                 **score(m2, naive[~in_train], FEATURES)})
    rows.append({"setup": "  same model, scored on point-in-time snapshots Sep-Dec",
                 **score(m2, pit_test, FEATURES)})
    rows.append({"setup": "point-in-time mart: train Mar-Aug, test Sep-Dec",
                 **score(fit(pit_train, FEATURES), pit_test, FEATURES)})
    return rows
