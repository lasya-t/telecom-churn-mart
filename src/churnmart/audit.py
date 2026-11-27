"""Prove the point-in-time mart can't see the future: scramble everything on or after a snapshot date,
rebuild, and check that snapshot's features are unchanged."""
from __future__ import annotations

import numpy as np
import pandas as pd

from churnmart.build import build


def scramble_after(sources: dict, cutoff: pd.Timestamp, seed: int = 1) -> dict:
    rng = np.random.default_rng(seed)
    out = {k: v.copy() for k, v in sources.items()}
    u = out["usage_weekly"]
    late = u.week_start >= cutoff
    u.loc[late, "data_gb"] = rng.uniform(0, 500, late.sum())
    t = out["tickets"]
    extra = t.sample(300, random_state=seed).assign(opened_at=cutoff + pd.to_timedelta(rng.integers(0, 60, 300), "D"),
                                                    resolved=False)
    out["tickets"] = pd.concat([t, extra], ignore_index=True)
    p = out["payments"]
    unknown = p.paid_at >= cutoff  # not yet paid at the cutoff: when it gets paid is the future
    p.loc[unknown, "paid_at"] = cutoff + pd.to_timedelta(rng.integers(0, 90, unknown.sum()), "D")
    pc = out["plan_changes"]
    out["plan_changes"] = pd.concat([pc, pc.assign(changed_at=cutoff + pd.Timedelta(days=3))], ignore_index=True)
    return out


def features_unchanged(sources: dict, snapshot: str = "2024-07-01", mart: str = "features_pit",
                       edit=None) -> list[str]:
    """Columns of `mart` at `snapshot` that changed when the future was scrambled (empty = point-in-time)."""
    cutoff = pd.Timestamp(snapshot)
    q = f"SELECT * FROM {mart} WHERE CAST(snapshot_date AS DATE) = DATE '{snapshot}' ORDER BY sub_id"
    a = build(sources=sources, edit=edit).sql(q).df()
    b = build(sources=scramble_after(sources, cutoff), edit=edit).sql(q).df()
    cols = [c for c in a.columns if c not in ("sub_id", "snapshot_date")]
    return [c for c in cols if c not in ("plan", "region")
            and not np.allclose(a[c].fillna(-1).astype(float), b[c].fillna(-1).astype(float))]


def forget_usage_bound(name: str, sql: str) -> str:
    """The classic slip: the usage join loses its upper bound, so 'last 4 weeks' includes weeks after."""
    if name != "20_features_point_in_time.sql":
        return sql
    return sql.replace("JOIN usage_weekly u ON u.sub_id = sn.sub_id AND u.week_start < sn.snapshot_date",
                       "JOIN usage_weekly u ON u.sub_id = sn.sub_id")
