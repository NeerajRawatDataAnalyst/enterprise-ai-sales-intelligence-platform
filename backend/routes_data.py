"""Dashboards, uploads and pipeline monitoring."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi import Path as PathParam
from starlette.concurrency import run_in_threadpool

from backend.state import F, St, User, allow
from core.rbac import Perm, Principal
from pipelines.contracts import CONTRACTS, UnexpectedFormat, match_contract
from pipelines.ingestion.landing import safe_name
from pipelines.ingestion.readers import read_table

router = APIRouter(prefix="/api", tags=["data"])


@router.get("/filters")
def filter_options(user: User, st: St) -> dict:
    return st.repo.reference(user)


@router.get("/dashboards/executive")
def executive(st: St, f: F, user: Principal = allow(Perm.EXECUTIVE)) -> dict:
    r = st.repo
    return {"summary": r.summary(user, f), "monthly": r.monthly(user, f), "markets": r.markets(user, f), "top_products": r.products(user, f, 8), "categories": r.categories(user, f),
            "attention": r.attention(user, f, 5)}


@router.get("/dashboards/sales")
def sales(st: St, f: F, user: Principal = allow(Perm.SALES)) -> dict:
    r = st.repo
    return {"summary": r.summary(user, f), "monthly": r.monthly(user, f), "markets": r.markets(user, f), "market_trend": r.market_trend(user, f), "distributors": r.distributors(user, f), "categories": r.categories(user, f),
            "promotions": {"summary": r.promotion_summary(user, f), "recent": r.promotions(user, f, 10)}}


@router.get("/dashboards/accounts")
def accounts(st: St, f: F, user: Principal = allow(Perm.ACCOUNTS)) -> dict:
    r = st.repo
    return {"summary": r.summary(user, f), "top": r.accounts(user, f, "revenue", 15), "declining": r.accounts(user, f, "decline", 10), "growing": r.accounts(user, f, "growth", 10), "attention": r.attention(user, f)}


@router.get("/accounts/{account_id}/trend")
def account_trend(account_id: Annotated[str, PathParam(pattern=r"^[A-Za-z0-9]{2,20}$")], st: St, user: Principal = allow(Perm.ACCOUNTS)) -> list[dict]:
    rows = st.repo.account_trend(user, account_id)
    if not rows:  # same answer whether it does not exist or is out of scope
        raise HTTPException(404, "Account not found.")
    return rows


@router.get("/dashboards/products")
def products(st: St, f: F, user: Principal = allow(Perm.PRODUCTS)) -> dict:
    r = st.repo
    return {"summary": r.summary(user, f), "categories": r.categories(user, f), "top": r.products(user, f, 15), "price_anomalies": r.price_anomalies(user, f), "price_changes": r.price_changes(user, f, 10),
            "monthly": r.product_months(user, f)}


# ---- uploads --------------------------------------------------------------------------------
@router.get("/uploads/formats")
def formats(user: Principal = allow(Perm.UPLOAD)) -> list[dict]:
    return [{"name": c.name, "dataset": c.dataset, "columns": list(c.columns)} for c in CONTRACTS]


@router.post("/uploads", status_code=202)
async def upload(files: list[UploadFile], st: St, user: Principal = allow(Perm.UPLOAD)) -> dict:
    """Checks each file's name, size and layout before storing it. Row-level validation happens in the pipeline."""
    if len(files) > 20:
        raise HTTPException(413, "Upload at most 20 files at a time.")
    limit, results = st.settings.max_upload_mb * 1024 * 1024, []
    for file in files:
        out: dict[str, Any] = {"file": (file.filename or "")[:120], "accepted": False}
        results.append(out)
        try:
            name = safe_name(file.filename or "")
            data = await file.read(limit + 1)
            if len(data) > limit:
                raise ValueError(f"file is larger than {st.settings.max_upload_mb} MB")
            frame = await run_in_threadpool(read_table, name, data)
            contract = match_contract(list(frame.columns))
        except (UnexpectedFormat, ValueError) as exc:
            out["error"] = str(exc)
            continue
        key = f"uploads/{datetime.now(UTC):%Y%m%d}/{uuid.uuid4().hex[:8]}_{name}"
        await run_in_threadpool(st.landing.write, key, data)
        out.update(accepted=True, layout=contract.name, dataset=contract.dataset, rows=len(frame))
    accepted = sum(r["accepted"] for r in results)
    await run_in_threadpool(lambda: st.audit.write(user, "data.upload", f"{accepted} of {len(results)} files", files=[r["file"] for r in results]))
    return {"files": results, "accepted": accepted}


# ---- pipeline -------------------------------------------------------------------------------
_RUN = ("batch_id, trigger_source, status, started_at, finished_at, duration_seconds, files_processed, files_skipped, files_rejected, records_received, "
        "records_processed, records_rejected, records_duplicate, error")


@router.get("/pipeline/runs")
def runs(st: St, user: Principal = allow(Perm.PIPELINE_VIEW)) -> dict:
    rows = st.engine.query(f"SELECT {_RUN} FROM ops.pipeline_runs ORDER BY started_at DESC LIMIT 30")
    return {"running": st.trigger.running, "runs": rows}


@router.get("/pipeline/runs/{batch_id}")
def run_detail(batch_id: str, st: St, user: Principal = allow(Perm.PIPELINE_VIEW)) -> dict:
    b = {"b": batch_id}
    run = st.engine.query(f"SELECT {_RUN} FROM ops.pipeline_runs WHERE batch_id = @b", b)
    if not run:
        raise HTTPException(404, "Run not found.")
    return {"run": run[0],
            "errors": st.engine.query("SELECT dataset, reason_code, record_count FROM ops.validation_errors WHERE batch_id = @b ORDER BY record_count DESC", b),
            "checks": st.engine.query("SELECT check_name, passed, failures FROM ops.quality_results WHERE batch_id = @b ORDER BY passed, check_name", b),
            "files": st.engine.query("SELECT source_file, dataset, status, rows_received, detail FROM ops.ingested_files WHERE batch_id = @b ORDER BY status DESC, source_file LIMIT 200", b),
            "rejected_sample": st.engine.query("SELECT source_file, row_number, reason_codes FROM staging.rejected_records WHERE batch_id = @b ORDER BY source_file, row_number LIMIT 50", b)}


@router.post("/pipeline/run", status_code=202)
def run_pipeline(st: St, user: Principal = allow(Perm.UPLOAD)) -> dict:
    status = st.trigger.start(f"portal:{user.email}")
    st.audit.write(user, "pipeline.run")
    return {"status": status}
