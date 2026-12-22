"""Warehouse engines.

All SQL in this repository is written once, in BigQuery's dialect, with logical dataset
names (raw / staging / analytics / ops). BigQueryEngine qualifies those names and runs it;
DuckDBEngine transpiles it with sqlglot, so local development and CI exercise the same statements.
"""
from __future__ import annotations

import concurrent.futures
import re
import threading
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

import pandas as pd
import sqlglot
from sqlglot import exp

from core.config import ROOT, Settings

DATASETS = ("raw", "staging", "analytics", "ops")
_TABLE = re.compile(r"\b(raw|staging|analytics|ops)\.([a-z_][a-z0-9_]*)\b")
SQL_DIR = ROOT / "sql"


class QueryTimeout(RuntimeError):
    pass


class ResultTooLarge(RuntimeError):
    pass


class Engine(Protocol):
    name: str

    def query(self, sql: str, params: dict[str, Any] | None = None, *, max_rows: int | None = None) -> list[dict[str, Any]]: ...
    def execute(self, sql: str, params: dict[str, Any] | None = None) -> None: ...
    def load(self, df: pd.DataFrame, table: str, *, replace: bool = False) -> None: ...
    def append(self, table: str, row: dict[str, Any]) -> None: ...
    def close(self) -> None: ...


@lru_cache(maxsize=1024)
def to_duckdb(sql: str) -> str:
    """Transpile one BigQuery statement, dropping storage options DuckDB does not have."""
    tree = sqlglot.parse_one(sql, read="bigquery")
    if isinstance(tree, exp.Create):
        if tree.kind == "TABLE":
            tree.set("properties", None)  # PARTITION BY / CLUSTER BY
        for pk in list(tree.find_all(exp.PrimaryKey)):
            pk.pop()  # NOT ENFORCED in BigQuery; uniqueness is asserted by sql/quality
    # BigQuery's DATE_TRUNC on a DATE returns a DATE; DuckDB returns a TIMESTAMP.
    tree = tree.transform(lambda n: exp.cast(n.copy(), "DATE") if isinstance(n, exp.DateTrunc) and not isinstance(n.parent, exp.Cast) else n)
    return tree.sql(dialect="duckdb")


class DuckDBEngine:
    name = "duckdb"

    def __init__(self, path: str = ":memory:", timeout: float = 30, max_rows: int = 5000) -> None:
        import duckdb

        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._duckdb = duckdb
        self._con = duckdb.connect(path)
        self._con.execute("SET GLOBAL TimeZone='UTC'")
        self._write = threading.RLock()
        self.timeout, self.max_rows = timeout, max_rows
        for ds in DATASETS:
            self._con.execute(f"CREATE SCHEMA IF NOT EXISTS {ds}")

    def _run(self, cur, sql: str, params: dict[str, Any] | None, timeout: float):
        text = to_duckdb(sql)
        used = {k: v for k, v in (params or {}).items() if re.search(rf"\${k}\b", text)}
        timer = threading.Timer(timeout, cur.interrupt)
        timer.start()
        try:
            return cur.execute(text, used) if used else cur.execute(text)
        except self._duckdb.InterruptException as exc:
            raise QueryTimeout(f"query exceeded {timeout}s") from exc
        finally:
            timer.cancel()

    def query(self, sql, params=None, *, max_rows=None):
        limit = max_rows or self.max_rows
        with self._con.cursor() as cur:
            res = self._run(cur, sql, params, self.timeout)
            cols = [d[0] for d in res.description]
            rows = res.fetchmany(limit + 1)
        if len(rows) > limit:
            raise ResultTooLarge(f"result exceeds {limit} rows")
        return [dict(zip(cols, r, strict=True)) for r in rows]

    def execute(self, sql, params=None):
        with self._write, self._con.cursor() as cur:
            self._run(cur, sql, params, 600)

    def load(self, df, table, *, replace=False):
        with self._write, self._con.cursor() as cur:
            if replace:
                cur.execute(f"DELETE FROM {table}")
            if len(df):
                cur.register("incoming_df", df)
                cur.execute(f"INSERT INTO {table} BY NAME SELECT * FROM incoming_df")
                cur.unregister("incoming_df")

    def append(self, table, row):
        self.load(pd.DataFrame([row]), table)

    def close(self):
        self._con.close()


class BigQueryEngine:
    name = "bigquery"

    def __init__(self, project: str, location: str, prefix: str, timeout: float = 30, max_rows: int = 5000,
                 max_bytes: int = 2 * 1024**3, client: Any = None) -> None:
        from google.cloud import bigquery

        self._bq = bigquery
        self.client = client or bigquery.Client(project=project, location=location)
        self.project, self.prefix = project, prefix
        self.timeout, self.max_rows, self.max_bytes = timeout, max_rows, max_bytes

    def qualify(self, sql: str) -> str:
        return _TABLE.sub(lambda m: f"`{self.project}.{self.prefix}{m[1]}.{m[2]}`", sql)

    def _params(self, sql: str, params: dict[str, Any] | None) -> list:
        bq, out = self._bq, []
        for name, value in (params or {}).items():
            if not re.search(rf"@{name}\b", sql):
                continue
            if isinstance(value, (list, tuple)):
                out.append(bq.ArrayQueryParameter(name, "STRING", list(value)))
                continue
            kind = ("BOOL" if isinstance(value, bool) else "INT64" if isinstance(value, int) else "FLOAT64" if isinstance(value, float)
                    else "TIMESTAMP" if isinstance(value, datetime) else "DATE" if isinstance(value, date) else "STRING")
            out.append(bq.ScalarQueryParameter(name, kind, value))
        return out

    def _job(self, sql, params, *, max_bytes: int | None, timeout: float):
        cfg = self._bq.QueryJobConfig(query_parameters=self._params(sql, params), labels={"app": "sales-intelligence"},
                                      maximum_bytes_billed=max_bytes, job_timeout_ms=int(timeout * 1000))
        return self.client.query(self.qualify(sql), job_config=cfg)

    def query(self, sql, params=None, *, max_rows=None):
        limit = max_rows or self.max_rows
        job = self._job(sql, params, max_bytes=self.max_bytes, timeout=self.timeout)
        try:
            rows = [dict(r.items()) for r in job.result(timeout=self.timeout, max_results=limit + 1)]
        except concurrent.futures.TimeoutError as exc:
            job.cancel()
            raise QueryTimeout(f"query exceeded {self.timeout}s") from exc
        if len(rows) > limit:
            raise ResultTooLarge(f"result exceeds {limit} rows")
        return rows

    def execute(self, sql, params=None):
        self._job(sql, params, max_bytes=None, timeout=600).result(timeout=660)

    def load(self, df, table, *, replace=False):
        if not len(df) and not replace:
            return
        dataset, name = table.split(".")
        ref = f"{self.project}.{self.prefix}{dataset}.{name}"
        schema = [f for f in self.client.get_table(ref).schema if f.name in df.columns]
        cfg = self._bq.LoadJobConfig(schema=schema, write_disposition="WRITE_TRUNCATE" if replace else "WRITE_APPEND")
        self.client.load_table_from_dataframe(df, ref, job_config=cfg).result()

    def append(self, table, row):
        """Single append-only rows use streaming; load jobs are limited to a daily quota per table."""
        dataset, name = table.split(".")
        doc = {k: v.isoformat() if isinstance(v, (date, datetime)) else v for k, v in row.items()}
        errors = self.client.insert_rows_json(f"{self.project}.{self.prefix}{dataset}.{name}", [doc])
        if errors:
            raise RuntimeError(f"streaming insert failed: {errors}")

    def close(self):
        self.client.close()


def make_engine(s: Settings) -> Engine:
    if s.warehouse == "bigquery":
        return BigQueryEngine(s.gcp_project, s.bq_location, s.bq_dataset_prefix, s.query_timeout_seconds, s.query_max_rows, s.query_max_bytes_billed)
    return DuckDBEngine(s.duckdb_path, s.query_timeout_seconds, s.query_max_rows)


def read_sql(folder: str) -> list[tuple[str, str]]:
    """Statements of sql/<folder> in filename order, split on semicolons at line ends."""
    out = []
    for path in sorted((SQL_DIR / folder).glob("*.sql")):
        text = "\n".join(ln for ln in path.read_text(encoding="utf-8").splitlines() if not ln.strip().startswith("--"))
        out += [(path.stem, stmt.strip()) for stmt in re.split(r";[ \t]*(?:\n|$)", text) if stmt.strip()]
    return out


def ensure_schema(engine: Engine) -> None:
    for folder in ("raw", "staging", "analytics/tables", "ops", "analytics/views"):
        for _, stmt in read_sql(folder):
            engine.execute(stmt)
