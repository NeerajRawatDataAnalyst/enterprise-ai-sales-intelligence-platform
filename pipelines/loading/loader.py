"""Warehouse writes. Every step can be repeated for the same file without changing the result."""
from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

import pandas as pd

from core.engine import Engine, read_sql
from pipelines.contracts import Contract

COLUMNS = {
    "markets": ["market_id", "market_name", "region", "currency_code"],
    "distributors": ["distributor_id", "distributor_name", "market_id", "tier"],
    "products": ["product_id", "product_name", "category", "subcategory", "brand", "pack_size", "base_price_usd", "standard_cost_usd"],
    "accounts": ["account_id", "account_name", "account_type", "market_id", "distributor_id", "name_was_missing"],
    "pricing": ["product_id", "market_id", "effective_from", "list_price_local", "currency_code"],
    "promotions": ["promotion_id", "promotion_name", "market_id", "category", "start_date", "end_date", "discount_pct", "spend_usd"],
    "sales_targets": ["market_id", "category", "target_month", "target_revenue_usd"],
    "inventory": ["snapshot_date", "product_id", "market_id", "on_hand_units", "safety_stock_units"],
    "sales": ["transaction_id", "sale_date", "distributor_id", "account_id", "product_id", "market_id", "quantity", "unit_price_local", "discount_pct",
              "currency_code", "fx_rate_usd", "source_channel", "source_file"],
}


def now() -> datetime:
    return datetime.now(UTC)


def payloads(df: pd.DataFrame) -> list[str]:
    return [json.dumps(r, ensure_ascii=False) for r in df.to_dict("records")]


def load_raw(engine: Engine, df: pd.DataFrame, *, file_hash: str, name: str, dataset: str, batch_id: str) -> None:
    engine.execute("DELETE FROM raw.source_records WHERE file_hash = @h", {"h": file_hash})  # clears a failed earlier attempt
    engine.load(pd.DataFrame({"file_hash": file_hash, "source_file": name, "dataset": dataset, "row_number": range(1, len(df) + 1),
                              "payload": payloads(df), "batch_id": batch_id, "ingested_at": now()}), "raw.source_records")


def merge_staging(engine: Engine, df: pd.DataFrame, contract: Contract, batch_id: str) -> None:
    """Load to a work table, then MERGE on the business key. Sales are insert-only: the first version wins."""
    ds, cols = contract.dataset, [*COLUMNS[contract.dataset], "batch_id"]
    work = f"staging.load_{ds}"
    on = " AND ".join(f"t.{k} = s.{k}" for k in contract.key)
    rest = [c for c in cols if c not in contract.key]
    update = "" if ds == "sales" else f"WHEN MATCHED THEN UPDATE SET {', '.join(f'{c} = s.{c}' for c in rest)} "
    engine.execute(f"CREATE OR REPLACE TABLE {work} AS SELECT * FROM staging.{ds} WHERE FALSE")
    engine.load(df.assign(batch_id=batch_id)[cols], work)
    engine.execute(f"MERGE staging.{ds} t USING {work} s ON {on} {update}"
                   f"WHEN NOT MATCHED THEN INSERT ({', '.join(cols)}) VALUES ({', '.join('s.' + c for c in cols)})")
    engine.execute(f"DROP TABLE {work}")


def load_rejects(engine: Engine, source: pd.DataFrame, reasons: pd.Series, *, file_hash: str, name: str, dataset: str, batch_id: str) -> None:
    engine.execute("DELETE FROM staging.rejected_records WHERE file_hash = @h", {"h": file_hash})
    if len(reasons):
        engine.load(pd.DataFrame({"batch_id": batch_id, "file_hash": file_hash, "source_file": name, "dataset": dataset, "row_number": reasons.index + 1,
                                  "reason_codes": reasons.to_numpy(), "payload": payloads(source.loc[reasons.index]), "rejected_at": now()}), "staging.rejected_records")


def load_fx(engine: Engine, fx: dict[str, float]) -> None:
    engine.load(pd.DataFrame({"currency_code": list(fx), "fx_rate_usd": list(fx.values())}), "staging.fx_rates", replace=True)


def ensure_dim_date(engine: Engine, start: date = date(2023, 1, 1), end: date = date(2029, 12, 31)) -> None:
    if engine.query("SELECT COUNT(*) AS n FROM analytics.dim_date")[0]["n"]:
        return
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    engine.load(pd.DataFrame([{"date_day": d, "year": d.year, "quarter": (d.month - 1) // 3 + 1, "month": d.month, "month_start": d.replace(day=1),
                               "month_name": d.strftime("%B"), "iso_week": d.isocalendar().week, "day_of_week": d.isoweekday(), "is_weekend": d.isoweekday() > 5}
                              for d in days]), "analytics.dim_date")


def build_analytics(engine: Engine, batch_id: str, full_refresh: bool) -> None:
    ensure_dim_date(engine)
    for _, stmt in read_sql("analytics/transform"):
        engine.execute(stmt, {"batch_id": batch_id, "full_refresh": full_refresh})


def run_quality_checks(engine: Engine, batch_id: str) -> list[dict]:
    results = []
    for _, stmt in read_sql("quality"):
        row = engine.query(stmt)[0]
        failures = int(row["failures"] or 0)
        results.append({"batch_id": batch_id, "check_name": row["check_name"], "passed": failures == 0, "failures": failures, "checked_at": now()})
    engine.load(pd.DataFrame(results), "ops.quality_results")
    return results
