"""Row validation. Every rule yields a mask of failing rows, tagged with a reason code."""
from __future__ import annotations

import pandas as pd

from pipelines.contracts import Contract

_REF_CODES = {"product_id": "UNKNOWN_PRODUCT", "account_id": "UNKNOWN_ACCOUNT", "distributor_id": "UNKNOWN_DISTRIBUTOR", "market_id": "UNKNOWN_MARKET"}


class Reasons:
    """Collects reason codes per row, in rule order."""

    def __init__(self, index: pd.Index) -> None:
        self.codes = pd.Series([""] * len(index), index=index, dtype=object)

    def add(self, mask: pd.Series, code: str) -> None:
        hit = mask.fillna(False).astype(bool)
        if hit.any():
            self.codes[hit] = self.codes[hit].map(lambda c: f"{c}|{code}" if c else code)

    @property
    def bad(self) -> pd.Series:
        return self.codes != ""


def _references(r: Reasons, df: pd.DataFrame, raw: pd.DataFrame, refs: dict[str, str], known: dict[str, set[str]]) -> None:
    for col, table in refs.items():
        r.add((raw[col] != "") & ~df[col].isin(known[table]), _REF_CODES[col])


def validate_master(df: pd.DataFrame, contract: Contract, raw: pd.DataFrame, known: dict[str, set[str]]) -> Reasons:
    r = Reasons(df.index)
    for col in contract.required:
        r.add(raw[col] == "", f"MISSING_{col.upper()}")
    for col in contract.numeric:
        r.add((raw[col] != "") & (df[col].isna() | (df[col] < 0)), "INVALID_NUMERIC")
    for col in contract.dates:
        r.add((raw[col] != "") & df[col].isna(), "INVALID_DATE")
    if "category" in df:
        r.add((raw["category"] != "") & (df["category"] == ""), "UNKNOWN_CATEGORY")
    _references(r, df, raw, contract.references, known)
    if {"start_date", "end_date"} <= set(df.columns):
        r.add(df["end_date"] < df["start_date"], "INVALID_DATE_RANGE")
    return r


def validate_sales(df: pd.DataFrame, raw: pd.DataFrame, known: dict[str, set[str]], currencies: set[str]) -> Reasons:
    r = Reasons(df.index)
    for col in ("transaction_id", "product_id", "account_id", "distributor_id"):
        r.add(raw[col] == "", f"MISSING_{col.upper()}")
    r.add(df["sale_date"].isna(), "INVALID_DATE")
    qty, price, disc = df["quantity"], df["unit_price_local"], df["discount_pct"]
    r.add(qty.isna() | (qty <= 0) | (qty % 1 != 0) | price.isna() | (price <= 0) | disc.isna() | (disc < 0) | (disc > 1), "INVALID_NUMERIC")
    r.add(~df["currency_code"].isin(currencies), "INVALID_CURRENCY")
    _references(r, df, raw, {"product_id": "products", "account_id": "accounts", "distributor_id": "distributors"}, known)
    return r
