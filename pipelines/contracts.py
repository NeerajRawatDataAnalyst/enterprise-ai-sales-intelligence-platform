"""Data contracts: which source layouts are accepted and how they map to canonical columns."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Contract:
    name: str
    dataset: str  # target staging table
    columns: dict[str, str]  # source header (lower case) -> canonical name
    key: tuple[str, ...]
    required: tuple[str, ...] = ()
    numeric: tuple[str, ...] = ()
    dates: tuple[str, ...] = ()
    discount_is_percent: bool = False
    channel: str = ""
    references: dict[str, str] = field(default_factory=dict)  # canonical column -> staging table


def _same(*cols: str) -> dict[str, str]:
    return {c: c for c in cols}


_SALES = {"dataset": "sales", "key": ("transaction_id",), "numeric": ("quantity", "unit_price_local", "discount_pct"), "dates": ("sale_date",)}

CONTRACTS: tuple[Contract, ...] = (
    Contract("markets", "markets", _same("market_id", "market_name", "region", "currency_code"), ("market_id",), ("market_id", "market_name", "currency_code")),
    Contract("distributors", "distributors", _same("distributor_id", "distributor_name", "market_id", "tier"), ("distributor_id",), ("distributor_id", "market_id"),
             references={"market_id": "markets"}),
    Contract("products", "products", _same("product_id", "product_name", "category", "subcategory", "brand", "pack_size", "base_price_usd", "standard_cost_usd"),
             ("product_id",), ("product_id", "product_name", "category", "base_price_usd", "standard_cost_usd"), ("base_price_usd", "standard_cost_usd")),
    Contract("accounts", "accounts", _same("account_id", "account_name", "account_type", "market_id", "distributor_id"), ("account_id",), ("account_id", "market_id"),
             references={"market_id": "markets", "distributor_id": "distributors"}),
    Contract("pricing", "pricing", _same("product_id", "market_id", "effective_from", "list_price_local", "currency_code"), ("product_id", "market_id", "effective_from"),
             ("product_id", "market_id", "effective_from", "list_price_local"), ("list_price_local",), ("effective_from",),
             references={"product_id": "products", "market_id": "markets"}),
    Contract("promotions", "promotions", _same("promotion_id", "promotion_name", "market_id", "category", "start_date", "end_date", "discount_pct", "spend_usd"),
             ("promotion_id",), ("promotion_id", "market_id", "category", "start_date", "end_date"), ("discount_pct", "spend_usd"), ("start_date", "end_date"),
             references={"market_id": "markets"}),
    Contract("sales_targets", "sales_targets", _same("market_id", "category", "target_month", "target_revenue_usd"), ("market_id", "category", "target_month"),
             ("market_id", "category", "target_month", "target_revenue_usd"), ("target_revenue_usd",), ("target_month",), references={"market_id": "markets"}),
    Contract("inventory", "inventory", _same("snapshot_date", "product_id", "market_id", "on_hand_units", "safety_stock_units"), ("snapshot_date", "product_id", "market_id"),
             ("snapshot_date", "product_id", "market_id", "on_hand_units", "safety_stock_units"), ("on_hand_units", "safety_stock_units"), ("snapshot_date",),
             references={"product_id": "products", "market_id": "markets"}),
    Contract("distributor_sales_report", columns={
        "txn_id": "transaction_id", "txn_date": "sale_date", "distributor_code": "distributor_id", "account_code": "account_id", "sku": "product_id",
        "qty": "quantity", "unit_price": "unit_price_local", "discount_pct": "discount_pct", "currency": "currency_code"},
        discount_is_percent=True, channel="Distributor report", **_SALES),
    Contract("retail_transactions", columns={
        "transaction id": "transaction_id", "transaction date": "sale_date", "retailer": "account_id", "product code": "product_id", "units": "quantity",
        "price": "unit_price_local", "disc rate": "discount_pct", "curr": "currency_code", "supplied by": "distributor_id"},
        channel="Retail feed", **_SALES),
    Contract("monthly_excel_export", columns={
        "invoice no": "transaction_id", "invoice date": "sale_date", "customer code": "account_id", "partner": "distributor_id", "item": "product_id",
        "quantity sold": "quantity", "unit price": "unit_price_local", "discount %": "discount_pct", "currency code": "currency_code"},
        discount_is_percent=True, channel="Excel export", **_SALES),
)

# Masters load before the data that refers to them.
LOAD_ORDER = {d: i for i, d in enumerate(("markets", "distributors", "products", "accounts", "pricing", "promotions", "sales_targets", "inventory", "sales"))}


class UnexpectedFormat(ValueError):
    """The file matches no contract or cannot be read."""


def match_contract(headers: list[str]) -> Contract:
    """Pick the most specific contract whose columns are all present. Extra columns are ignored."""
    have = {h.strip().lower() for h in headers}
    full = [c for c in CONTRACTS if set(c.columns) <= have]
    if full:
        return max(full, key=lambda c: len(c.columns))
    closest = max(CONTRACTS, key=lambda c: len(have & set(c.columns)) / len(c.columns))
    raise UnexpectedFormat(f"no matching layout; closest is '{closest.name}', missing columns: {', '.join(sorted(set(closest.columns) - have))}")
