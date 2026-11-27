import pytest

from churnmart.audit import features_unchanged, forget_usage_bound
from churnmart.build import build
from churnmart.model import experiment
from churnmart.sources import make_sources


@pytest.fixture(scope="module")
def small():
    return make_sources(600, seed=3)


@pytest.fixture(scope="module")
def con(small):
    return build(sources=small)


def test_snapshots_only_hold_active_subscribers(con):
    bad = con.execute("""SELECT count(*) FROM snapshots s JOIN churn_events c USING (sub_id)
                     WHERE c.churned_at < s.snapshot_date""").fetchall()[0][0]
    assert bad == 0


def test_label_window_is_30_days(con):
    rows = con.sql("""SELECT l.churn_30d, datediff('day', l.snapshot_date, c.churned_at) AS d
                      FROM labels l JOIN churn_events c USING (sub_id)""").df()
    assert rows[rows.churn_30d].d.between(0, 29).all()
    assert (rows[~rows.churn_30d].d >= 30).all()


def test_point_in_time_features_ignore_the_future(small):
    assert features_unchanged(small) == []


def test_audit_catches_a_missing_bound(small):
    assert "gb_last_4w" in features_unchanged(small, edit=forget_usage_bound)


def test_unpaid_bill_counts_as_late_once_overdue(con):
    # a bill due before the snapshot and paid after it was already late at the snapshot
    late = con.execute("""SELECT count(*) FROM features_pit WHERE late_bills_3m > 0""").fetchall()[0][0]
    assert late > 0


def test_naive_notebook_score_collapses_in_production():
    rows = {r["setup"].strip(): r for r in experiment(build(sources=make_sources(2500, seed=4)))}
    notebook = rows["naive customer table, random split (what the notebook shows)"]
    production = rows["same model, scored on point-in-time snapshots Sep-Dec (what production sees)"]
    honest = rows["point-in-time mart: train Mar-Aug, test Sep-Dec"]
    assert notebook["auc"] > 0.95 and production["auc"] < honest["auc"] - 0.1
