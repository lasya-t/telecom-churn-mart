"""Load the raw tables into DuckDB and build snapshots, labels and both feature marts."""
from __future__ import annotations

from pathlib import Path

import duckdb

from churnmart.sources import make_sources

SQL = Path(__file__).resolve().parents[2] / "sql"


def load(con, sources: dict) -> None:
    for name, df in sources.items():
        con.register(f"_{name}", df)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _{name}")
        con.unregister(f"_{name}")


def build(con=None, sources: dict | None = None, edit=None):
    """`edit(filename, sql) -> sql` lets a test break a query on purpose."""
    con = con or duckdb.connect()
    load(con, sources or make_sources())
    for f in ("10_snapshots.sql", "20_features_point_in_time.sql", "21_features_naive.sql"):
        sql = (SQL / f).read_text()
        con.execute(edit(f, sql) if edit else sql)
    return con
