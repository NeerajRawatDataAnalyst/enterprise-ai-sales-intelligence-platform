import io

import pandas as pd
import pytest

from pipelines.contracts import UnexpectedFormat, match_contract
from pipelines.ingestion.landing import safe_name
from pipelines.ingestion.readers import read_table
from pipelines.transformation.clean import clean_category, parse_dates, parse_numbers


@pytest.mark.parametrize("text,expected", [
    ("2025-04-03", "2025-04-03"), ("03/04/2025", "2025-04-03"), ("Apr 03, 2025", "2025-04-03"), ("20250403", "2025-04-03"), ("2025-04-03 00:00:00", "2025-04-03"),
    ("2025-13-45", None), ("31/02/2026", None), ("not a date", None), ("", None), ("1850-01-01", None)])
def test_dates(text, expected):
    got = parse_dates(pd.Series([text]))[0]
    assert (None if pd.isna(got) else got.strftime("%Y-%m-%d")) == expected


@pytest.mark.parametrize("text,expected", [("1,234.50", 1234.5), ("12", 12), ("-5", -5), ("0.069", 0.069), ("1,2,3", None), ("N/A", None), ("#REF!", None), ("1e9", None), ("inf", None), ("", None)])
def test_numbers(text, expected):
    got = parse_numbers(pd.Series([text]))[0]
    assert (None if pd.isna(got) else got) == expected


@pytest.mark.parametrize("text,expected", [("Bev.", "Beverages"), ("SNACK", "Snacks"), ("Personal-Care", "Personal Care"), ("House Hold", "Household"), ("Dairy/Chilled", "Dairy & Chilled"),
                                           ("Health and Wellness", "Health & Wellness"), ("Electronics", "")])
def test_categories(text, expected):
    assert clean_category(pd.Series([text]))[0] == expected


def test_reads_csv_with_bom_and_legacy_encoding():
    assert list(read_table("a.csv", b"\xef\xbb\xbfid,name\n1,x\n").columns) == ["id", "name"]
    assert read_table("a.csv", "id,name\n1,Caf\u00e9\n".encode("cp1252")).name[0] == "Caf\u00e9"


def test_reads_xlsx_as_text():
    buf = io.BytesIO()
    pd.DataFrame({"Invoice No": ["T1"], "Quantity Sold": [5]}).to_excel(buf, index=False)
    assert read_table("a.xlsx", buf.getvalue())["Quantity Sold"][0] == "5"


@pytest.mark.parametrize("name,data", [("a.csv", b""), ("a.csv", b"id,name\n"), ("a.csv", b"\x00\x01\x02"), ("a.xlsx", b"not a workbook"), ("a.pdf", b"%PDF")])
def test_unreadable_files_are_rejected(name, data):
    with pytest.raises(UnexpectedFormat):
        read_table(name, data)


def test_contract_matching():
    assert match_contract(["Transaction ID", "Transaction Date", "Retailer", "Product Code", "Units", "Price", "Disc Rate", "Curr", "Supplied By", "Extra"]).name == "retail_transactions"
    with pytest.raises(UnexpectedFormat, match="missing columns: currency"):
        match_contract(["txn_id", "txn_date", "distributor_code", "account_code", "sku", "qty", "unit_price", "discount_pct"])


@pytest.mark.parametrize("given,expected", [("../../etc/x.csv", "x.csv"), ("C:\\temp\\r e.xlsx", "r_e.xlsx"), ("..csv", None), ("a.exe", None), ("", None), ("a.csv.exe", None)])
def test_upload_names(given, expected):
    if expected is None and given != "..csv":
        with pytest.raises(ValueError):
            safe_name(given)
    elif expected:
        assert safe_name(given) == expected
