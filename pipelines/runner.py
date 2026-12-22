"""Pipeline entry point.

    python -m pipelines.runner            # process every new file in the landing zone

Files are identified by content hash, so re-running is safe: finished files are skipped, and a
file whose run failed half-way is re-applied through idempotent merges.
"""
from __future__ import annotations

import argparse
import hashlib
import logging
import sys
import threading
import time
import uuid
from collections import Counter
from dataclasses import asdict, dataclass, field

import pandas as pd

from core.config import get_settings
from core.engine import Engine, ensure_schema, make_engine
from core.logs import configure
from pipelines.contracts import LOAD_ORDER, Contract, UnexpectedFormat, match_contract
from pipelines.ingestion.landing import Landing, make_landing
from pipelines.ingestion.readers import read_table
from pipelines.loading import loader
from pipelines.transformation.transform import Result, transform_master, transform_sales

log = logging.getLogger("pipeline")
# Synthetic constants (docs/data-model.md). A test keeps them equal to the generator's.
FX_USD = {"USD": 1.0, "GBP": 1.27, "EUR": 1.08, "INR": 0.012, "AED": 0.272, "AUD": 0.66, "BRL": 0.18}
_RUN_LOCK = threading.Lock()
_BIG = 5_000_000


class PipelineBusy(RuntimeError):
    pass


@dataclass
class RunSummary:
    batch_id: str
    trigger_source: str
    status: str = "RUNNING"
    started_at: object = None
    finished_at: object = None
    duration_seconds: float = 0.0
    files_processed: int = 0
    files_skipped: int = 0
    files_rejected: int = 0
    records_received: int = 0
    records_processed: int = 0
    records_rejected: int = 0
    records_duplicate: int = 0
    error: str | None = None
    errors: Counter = field(default_factory=Counter)

    def row(self) -> dict:
        d = asdict(self)
        d.pop("errors")
        return d


class Pipeline:
    def __init__(self, engine: Engine, landing: Landing) -> None:
        self.engine, self.landing = engine, landing

    def _ids(self, table: str, col: str) -> set[str]:
        return {r["v"] for r in self.engine.query(f"SELECT DISTINCT {col} AS v FROM staging.{table}", max_rows=_BIG)}

    def _record_file(self, s: RunSummary, file_hash: str, name: str, dataset: str, contract: str, status: str, rows: int, detail: str = "") -> None:
        self.engine.load(pd.DataFrame([{"file_hash": file_hash, "source_file": name, "dataset": dataset, "contract": contract, "status": status, "rows_received": rows,
                                        "detail": detail, "batch_id": s.batch_id, "processed_at": loader.now()}]), "ops.ingested_files")

    def _transform(self, frame: pd.DataFrame, c: Contract) -> Result:
        known = {t: self._ids(t, col) for t, col in (("markets", "market_id"), ("distributors", "distributor_id"), ("products", "product_id"), ("accounts", "account_id"))}
        if c.dataset != "sales":
            return transform_master(frame, c, known)
        markets = {r["account_id"]: r["market_id"] for r in self.engine.query("SELECT account_id, market_id FROM staging.accounts", max_rows=_BIG)}
        return transform_sales(frame, c, known, markets, FX_USD, self._ids("sales", "transaction_id"))

    def _process(self, s: RunSummary, name: str, file_hash: str, frame: pd.DataFrame, c: Contract) -> None:
        meta = {"file_hash": file_hash, "name": name, "dataset": c.dataset, "batch_id": s.batch_id}
        loader.load_raw(self.engine, frame, **meta)
        res = self._transform(frame, c)
        loader.merge_staging(self.engine, res.accepted.assign(source_file=name) if c.dataset == "sales" else res.accepted, c, s.batch_id)
        loader.load_rejects(self.engine, frame, res.reasons, **meta)
        s.files_processed += 1
        s.records_received += len(frame)
        s.records_processed += len(res.accepted)
        s.records_rejected += len(res.reasons)
        s.records_duplicate += res.duplicates
        for codes in res.reasons:
            for code in codes.split("|"):
                s.errors[(c.dataset, code)] += 1
        for code, n in (("DUPLICATE_RECORD", res.duplicates), ("ACCOUNT_NAME_FILLED", res.names_filled)):
            if n:
                s.errors[(c.dataset, code)] += n
        log.info("file staged", extra={"fields": {"batch_id": s.batch_id, "file": name, "contract": c.name, "received": len(frame),
                                                  "accepted": len(res.accepted), "rejected": len(res.reasons), "duplicates": res.duplicates}})

    def run(self, trigger: str = "manual") -> RunSummary:
        if not _RUN_LOCK.acquire(blocking=False):
            raise PipelineBusy("a pipeline run is already in progress")
        s = RunSummary(batch_id=uuid.uuid4().hex[:12], trigger_source=trigger, started_at=loader.now())
        t0 = time.perf_counter()
        try:
            ensure_schema(self.engine)
            loader.load_fx(self.engine, FX_USD)
            self._run_files(s)
            if s.status == "RUNNING":
                s.status = "PARTIAL" if s.files_rejected else "SUCCESS"
        except Exception as exc:
            log.exception("pipeline failed")
            s.status, s.error = "FAILED", f"{type(exc).__name__}: {exc}"[:500]
        finally:
            s.finished_at, s.duration_seconds = loader.now(), round(time.perf_counter() - t0, 2)
            try:
                self._record_run(s)
            finally:
                _RUN_LOCK.release()
        return s

    def _collect(self, s: RunSummary) -> list[tuple[str, str, pd.DataFrame, Contract]]:
        """Read every unseen file and match it to a contract; reject what fits none."""
        done = {r["file_hash"] for r in self.engine.query("SELECT DISTINCT file_hash FROM ops.ingested_files", max_rows=_BIG)}
        ready = []
        for name in self.landing.list():
            data = self.landing.read(name)
            h = hashlib.sha256(data).hexdigest()
            if h in done:
                s.files_skipped += 1
                continue
            done.add(h)
            try:
                frame = read_table(name, data)
                ready.append((name, h, frame, match_contract(list(frame.columns))))
            except UnexpectedFormat as exc:
                s.files_rejected += 1
                s.errors[("file", "UNEXPECTED_FORMAT")] += 1
                self._record_file(s, h, name, "unknown", "", "REJECTED", 0, str(exc)[:500])
                log.warning("file rejected", extra={"fields": {"file": name, "reason": str(exc)}})
        return sorted(ready, key=lambda r: (LOAD_ORDER[r[3].dataset], r[0]))

    def _run_files(self, s: RunSummary) -> None:
        ready = self._collect(s)
        if not ready:
            return
        for name, h, frame, c in ready:
            self._process(s, name, h, frame, c)
        # A run that failed after staging leaves facts behind; a full refresh repairs that.
        behind = self.engine.query("SELECT (SELECT COUNT(*) FROM staging.sales WHERE batch_id <> @b) - (SELECT COUNT(*) FROM analytics.fact_sales) AS n", {"b": s.batch_id})[0]["n"]
        masters = any(c.dataset != "sales" for *_, c in ready)
        loader.build_analytics(self.engine, s.batch_id, full_refresh=masters or behind != 0)
        checks = loader.run_quality_checks(self.engine, s.batch_id)
        for name, h, frame, c in ready:  # marked done only after everything above succeeded
            self._record_file(s, h, name, c.dataset, c.name, "LOADED", len(frame))
        if not all(c["passed"] for c in checks):
            s.status = "QUALITY_FAILED"

    def _record_run(self, s: RunSummary) -> None:
        self.engine.load(pd.DataFrame([s.row()]).astype({"error": "string"}), "ops.pipeline_runs")
        if s.errors:
            self.engine.load(pd.DataFrame([{"batch_id": s.batch_id, "dataset": d, "reason_code": c, "record_count": n} for (d, c), n in sorted(s.errors.items())]),
                             "ops.validation_errors")
        log.info("pipeline finished", extra={"fields": {**s.row(), "validation_errors": {f"{d}.{c}": n for (d, c), n in s.errors.items()}}})


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--trigger", default="manual")
    args = ap.parse_args()
    cfg = get_settings()
    configure(cfg.log_level)
    engine = make_engine(cfg)
    try:
        s = Pipeline(engine, make_landing(cfg)).run(args.trigger)
    finally:
        engine.close()
    print(f"{s.status}: received {s.records_received:,} | processed {s.records_processed:,} | rejected {s.records_rejected:,} | "
          f"duplicates {s.records_duplicate:,} | files {s.files_processed} new, {s.files_skipped} skipped, {s.files_rejected} rejected | {s.duration_seconds}s")
    return 0 if s.status in ("SUCCESS", "PARTIAL") else 1


if __name__ == "__main__":
    sys.exit(main())
