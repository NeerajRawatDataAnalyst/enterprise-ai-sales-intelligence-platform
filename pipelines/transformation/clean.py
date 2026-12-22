"""Column-level cleaning. Pure functions: text in, typed values out, unparseable values become null."""
from __future__ import annotations

import re

import pandas as pd

CATEGORIES = ("Beverages", "Snacks", "Personal Care", "Household", "Dairy & Chilled", "Health & Wellness")
_KEY = {re.sub(r"[^a-z]", "", c.lower().replace("&", "and")): c for c in CATEGORIES}
_KEY |= {"bev": "Beverages", "snack": "Snacks", "dairychilled": "Dairy & Chilled", "healthwellness": "Health & Wellness"}
# Order matters: slashed dates are day-first by contract, so 03/04/2025 is 3 April.
DATE_FORMATS = ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%b %d, %Y", "%Y%m%d")


def standardise_columns(df: pd.DataFrame, mapping: dict[str, str]) -> pd.DataFrame:
    lookup = {c.strip().lower(): c for c in df.columns}
    return pd.DataFrame({canon: df[lookup[src]].str.strip() for src, canon in mapping.items()})


def parse_dates(s: pd.Series) -> pd.Series:
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[us]")
    for fmt in DATE_FORMATS:
        todo = out.isna()
        if not todo.any():
            break
        out[todo] = pd.to_datetime(s[todo], format=fmt, errors="coerce").astype("datetime64[us]")
    return out.where((out >= pd.Timestamp("2015-01-01")) & (out < pd.Timestamp("2040-01-01")))


def parse_numbers(s: pd.Series) -> pd.Series:
    grouped = s.str.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?")  # accept 1,234.50 but not 1,2,3
    text = s.where(~grouped, s.str.replace(",", "", regex=False))
    return pd.to_numeric(text.where(text.str.fullmatch(r"-?\d+(\.\d+)?")), errors="coerce").astype("float64")


def clean_code(s: pd.Series) -> pd.Series:
    return s.str.strip().str.upper()


def clean_category(s: pd.Series) -> pd.Series:
    key = s.str.lower().str.replace("&", "and", regex=False).str.replace(r"[^a-z]", "", regex=True)
    return key.map(_KEY).fillna("")
