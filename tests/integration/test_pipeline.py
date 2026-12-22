"""The full pipeline on DuckDB, compared with what the generator says it planted."""
import json

import pandas as pd
import pytest

from core.engine import DuckDBEngine
from data_generator.generate import generate
from pipelines.ingestion.landing import GCSLanding, LocalLanding
from pipelines.runner import Pipeline


def one(engine, sql):
    return next(iter(engine.query(sql, max_rows=10)[0].values()))


def test_counts_match_the_manifest_exactly(warehouse, dataset):
    want, got = dataset[1]["expected_quality"], warehouse.summary
    assert {c: n for (d, c), n in got.errors.items() if d == "sales" and c not in ("DUPLICATE_RECORD", "ACCOUNT_NAME_FILLED")} == want["rejected"]
    assert got.errors[("sales", "DUPLICATE_RECORD")] == want["duplicates_removed"]
    assert got.errors[("products", "DUPLICATE_RECORD")] == want["duplicate_products"]
    assert one(warehouse, "SELECT COUNT(*) AS n FROM analytics.fact_sales") == want["loaded_sales"]
    assert got.records_received == got.records_processed + got.records_rejected + got.records_duplicate


def test_quality_checks_pass(warehouse):
    rows = warehouse.query("SELECT check_name, passed FROM ops.quality_results")
    assert len(rows) >= 9 and all(r["passed"] for r in rows)


def test_no_double_counting(warehouse):
    fact = one(warehouse, "SELECT SUM(net_sales_usd) AS v FROM analytics.fact_sales")
    for view, col in (("v_sales_enriched", "revenue_usd"), ("v_account_performance", "revenue_usd"), ("v_product_sales_trends", "revenue_usd"), ("v_budget_vs_actual", "revenue_usd")):
        assert one(warehouse, f"SELECT SUM({col}) AS v FROM analytics.{view}") == pytest.approx(fact, rel=1e-9), view
    assert one(warehouse, "SELECT COUNT(*) - COUNT(DISTINCT transaction_id) AS n FROM analytics.fact_sales") == 0


def test_rejected_rows_keep_their_reason_and_source(warehouse):
    rows = warehouse.query("SELECT source_file, row_number, reason_codes FROM staging.rejected_records LIMIT 20")
    assert rows and all(r["source_file"] and r["reason_codes"] and r["row_number"] for r in rows)


def test_second_run_changes_nothing(warehouse, dataset):
    before = one(warehouse, "SELECT COUNT(*) AS n FROM analytics.fact_sales")
    s = Pipeline(warehouse, LocalLanding(dataset[0])).run("again")
    assert (s.status, s.files_processed, s.records_processed) == ("SUCCESS", 0, 0) and s.files_skipped == len(dataset[1]["files"])
    assert one(warehouse, "SELECT COUNT(*) AS n FROM analytics.fact_sales") == before


@pytest.fixture
def small(tmp_path):
    generate(tmp_path, n_sales=3000, n_products=60)
    engine = DuckDBEngine()
    landing = LocalLanding(tmp_path)
    assert Pipeline(engine, landing).run().status == "SUCCESS"
    yield engine, landing
    engine.close()


def sale(engine, **kw):
    a = engine.query("SELECT a.account_id, a.distributor_id, p.product_id FROM staging.accounts a CROSS JOIN staging.products p ORDER BY 1, 3 LIMIT 1")[0]
    row = {"txn_id": "NEW1", "txn_date": "2026-11-30", "distributor_code": a["distributor_id"], "account_code": a["account_id"], "sku": a["product_id"], "qty": "10", "unit_price": "5.00",
           "discount_pct": "0.1", "currency": "USD"}
    row.update(kw)
    return pd.DataFrame([row]).to_csv(index=False).encode()


def test_incremental_load_and_bad_file(small):
    engine, landing = small
    before = one(engine, "SELECT COUNT(*) AS n FROM analytics.fact_sales")
    landing.write("uploads/new.csv", sale(engine))
    landing.write("uploads/wrong.csv", b"foo,bar\n1,2\n")
    s = Pipeline(engine, landing).run()
    assert (s.status, s.files_processed, s.files_rejected) == ("PARTIAL", 1, 1)
    assert one(engine, "SELECT COUNT(*) AS n FROM analytics.fact_sales") == before + s.records_processed
    # the same transaction in a different file is a duplicate, not a second sale
    landing.write("uploads/again.csv", sale(engine, qty="99"))
    s = Pipeline(engine, landing).run()
    assert s.records_duplicate + s.records_rejected == 1 and s.records_processed == 0


def test_failed_run_is_recorded_and_the_next_one_recovers(small, monkeypatch):
    engine, landing = small
    before = one(engine, "SELECT COUNT(*) AS n FROM analytics.fact_sales")
    landing.write("uploads/new.csv", sale(engine))
    from pipelines.loading import loader
    real = loader.build_analytics
    monkeypatch.setattr(loader, "build_analytics", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("warehouse went away")))
    s = Pipeline(engine, landing).run()
    assert s.status == "FAILED" and "warehouse went away" in s.error
    monkeypatch.setattr(loader, "build_analytics", real)
    assert Pipeline(engine, landing).run().status == "SUCCESS"
    staged = one(engine, "SELECT COUNT(*) AS n FROM staging.sales")
    assert one(engine, "SELECT COUNT(*) AS n FROM analytics.fact_sales") == staged >= before


def test_generator_is_reproducible(tmp_path):
    assert generate(tmp_path / "a", n_sales=3000, n_products=60) == generate(tmp_path / "b", n_sales=3000, n_products=60)


def test_manifest_is_labelled_synthetic(dataset):
    assert "Synthetic" in json.loads((dataset[0] / "MANIFEST.json").read_text())["notice"]


class FakeBlob:
    def __init__(self, store, name):
        self.store, self.name = store, name

    def upload_from_string(self, data, **kw):
        self.store[self.name] = data

    def download_as_bytes(self, **kw):
        return self.store[self.name]


class FakeBucket:
    def __init__(self):
        self.store = {}

    def blob(self, name):
        return FakeBlob(self.store, name)

    def list_blobs(self, **kw):
        return [FakeBlob(self.store, n) for n in self.store]


def test_cloud_storage_landing_mocked():
    """Exercises our adapter only; no bucket is involved."""
    bucket = FakeBucket()
    landing = GCSLanding("bucket", client=type("C", (), {"bucket": lambda self, n: bucket, "list_blobs": lambda self, *a, **k: bucket.list_blobs()})())
    landing.write("uploads/a.csv", b"x,y\n1,2\n")
    assert landing.list() == ["uploads/a.csv"] and landing.read("uploads/a.csv") == b"x,y\n1,2\n"
