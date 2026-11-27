"""python -m churnmart"""
import pandas as pd

from churnmart.audit import features_unchanged, forget_usage_bound
from churnmart.build import build
from churnmart.model import experiment
from churnmart.sources import make_sources

pd.set_option("display.width", 160)


def main() -> None:
    sources = make_sources()
    con = build(sources=sources)
    n, pos = con.execute("SELECT count(*), sum(churn_30d::int) FROM labels").fetchall()[0]
    print(f"subscribers=5000  snapshots Mar-Dec 2024: {n} rows, {pos} churn in the next 30 days ({pos / n:.2%})")
    print("\n== models")
    print(pd.DataFrame(experiment(con)).to_string(index=False))
    small = make_sources(800, seed=2)
    print("\n== audit: features that changed when everything from 2024-07-01 on was scrambled")
    print("point-in-time mart:          ", features_unchanged(small) or "none")
    print("with the usage bound dropped:", features_unchanged(small, edit=forget_usage_bound))


if __name__ == "__main__":
    main()
