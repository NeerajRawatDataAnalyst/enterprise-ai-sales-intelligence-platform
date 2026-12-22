"""Read CSV / XLSX bytes into an all-text DataFrame. Typing happens later, so nothing is lost."""
from __future__ import annotations

import io
import zipfile

import pandas as pd

from pipelines.contracts import UnexpectedFormat

MAX_ROWS = 500_000
MAX_UNCOMPRESSED = 300 * 1024 * 1024


def _read(name: str, data: bytes) -> pd.DataFrame:
    if name.lower().endswith(".xlsx"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:  # guard against zip bombs before parsing
            if sum(i.file_size for i in z.infolist()) > MAX_UNCOMPRESSED:
                raise UnexpectedFormat("workbook expands beyond the allowed size")
        return pd.read_excel(io.BytesIO(data), dtype=str, engine="openpyxl", nrows=MAX_ROWS + 1)
    if not name.lower().endswith(".csv"):
        raise UnexpectedFormat("unsupported file type")
    if b"\x00" in data[:4096]:
        raise UnexpectedFormat("file is not text")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252")
    return pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, nrows=MAX_ROWS + 1)


def read_table(name: str, data: bytes) -> pd.DataFrame:
    if not data:
        raise UnexpectedFormat("file is empty")
    try:
        df = _read(name, data)
    except UnexpectedFormat:
        raise
    except Exception as exc:
        raise UnexpectedFormat(f"file could not be parsed ({type(exc).__name__})") from exc
    if df.empty:
        raise UnexpectedFormat("file has no data rows")
    if len(df) > MAX_ROWS:
        raise UnexpectedFormat(f"file exceeds {MAX_ROWS} rows; split it")
    df.columns = [str(c).strip() for c in df.columns]
    return df.fillna("").astype(str)
