"""Turn a raw text frame into typed, validated, de-duplicated staging rows."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from pipelines.contracts import Contract
from pipelines.transformation import clean
from pipelines.validation.rules import Reasons, validate_master, validate_sales

CODES = ("transaction_id", "product_id", "account_id", "distributor_id", "market_id", "promotion_id", "currency_code")


@dataclass
class Result:
    accepted: pd.DataFrame
    reasons: pd.Series  # reason codes of rejected rows, indexed like the source
    duplicates: int
    names_filled: int = 0


def _typed(raw: pd.DataFrame, c: Contract) -> pd.DataFrame:
    df = raw.copy()
    for col in CODES:
        if col in df:
            df[col] = clean.clean_code(df[col])
    for col in c.numeric:
        df[col] = clean.parse_numbers(df[col])
    for col in c.dates:
        df[col] = clean.parse_dates(df[col])
    if "category" in df:
        df["category"] = clean.clean_category(df["category"])
    return df


def _finish(df: pd.DataFrame, reasons: Reasons, c: Contract, existing: set[str]) -> tuple[pd.DataFrame, int]:
    good = df[~reasons.bad]
    unique = good.drop_duplicates(list(c.key), keep="first")
    if existing:
        unique = unique[~unique[c.key[0]].isin(existing)]
    unique = unique.copy()
    for col in c.dates:
        unique[col] = unique[col].dt.date
    return unique, len(good) - len(unique)


def transform_master(source: pd.DataFrame, c: Contract, known: dict[str, set[str]]) -> Result:
    raw = clean.standardise_columns(source, c.columns)
    df = _typed(raw, c)
    reasons = validate_master(df, c, raw, known)
    filled = 0
    if c.dataset == "accounts":  # a missing name is repairable: the account is still identifiable
        missing = df["account_name"] == ""
        filled = int((missing & ~reasons.bad).sum())
        df["name_was_missing"] = missing
        df.loc[missing, "account_name"] = "Unnamed account " + df.loc[missing, "account_id"]
    out, dups = _finish(df, reasons, c, set())
    for col in ("on_hand_units", "safety_stock_units"):
        if col in out:
            out[col] = out[col].astype("int64")
    return Result(out, reasons.codes[reasons.bad], dups, filled)


def transform_sales(source: pd.DataFrame, c: Contract, known: dict[str, set[str]], account_market: dict[str, str], fx: dict[str, float], existing: set[str]) -> Result:
    raw = clean.standardise_columns(source, c.columns)
    df = _typed(raw, c)
    if c.discount_is_percent:
        df["discount_pct"] = df["discount_pct"] / 100
    reasons = validate_sales(df, raw, known, set(fx))
    out, dups = _finish(df, reasons, c, existing)
    out = out.assign(quantity=out.quantity.astype("int64"), market_id=out.account_id.map(account_market), fx_rate_usd=out.currency_code.map(fx).astype("float64"),
                     source_channel=c.channel)
    return Result(out, reasons.codes[reasons.bad], dups)
