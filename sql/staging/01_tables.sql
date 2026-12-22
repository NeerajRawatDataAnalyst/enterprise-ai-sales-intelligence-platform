-- Typed, cleaned, de-duplicated records. One table per business entity.
CREATE TABLE IF NOT EXISTS staging.markets (
  market_id STRING NOT NULL, market_name STRING, region STRING, currency_code STRING, batch_id STRING
);
CREATE TABLE IF NOT EXISTS staging.distributors (
  distributor_id STRING NOT NULL, distributor_name STRING, market_id STRING, tier STRING, batch_id STRING
);
CREATE TABLE IF NOT EXISTS staging.products (
  product_id STRING NOT NULL, product_name STRING, category STRING, subcategory STRING, brand STRING, pack_size STRING,
  base_price_usd FLOAT64, standard_cost_usd FLOAT64, batch_id STRING
);
CREATE TABLE IF NOT EXISTS staging.accounts (
  account_id STRING NOT NULL, account_name STRING, account_type STRING, market_id STRING, distributor_id STRING,
  name_was_missing BOOL, batch_id STRING
);
CREATE TABLE IF NOT EXISTS staging.pricing (
  product_id STRING NOT NULL, market_id STRING NOT NULL, effective_from DATE NOT NULL, list_price_local FLOAT64,
  currency_code STRING, batch_id STRING
);
CREATE TABLE IF NOT EXISTS staging.promotions (
  promotion_id STRING NOT NULL, promotion_name STRING, market_id STRING, category STRING, start_date DATE, end_date DATE,
  discount_pct FLOAT64, spend_usd FLOAT64, batch_id STRING
);
CREATE TABLE IF NOT EXISTS staging.sales_targets (
  market_id STRING NOT NULL, category STRING NOT NULL, target_month DATE NOT NULL, target_revenue_usd FLOAT64, batch_id STRING
);
CREATE TABLE IF NOT EXISTS staging.inventory (
  snapshot_date DATE NOT NULL, product_id STRING NOT NULL, market_id STRING NOT NULL, on_hand_units INT64,
  safety_stock_units INT64, batch_id STRING
);
-- Grain: one accepted sales transaction. unit_price is local currency; discount_pct is a fraction.
CREATE TABLE IF NOT EXISTS staging.sales (
  transaction_id STRING NOT NULL, sale_date DATE NOT NULL, distributor_id STRING, account_id STRING, product_id STRING,
  market_id STRING, quantity INT64, unit_price_local FLOAT64, discount_pct FLOAT64, currency_code STRING, fx_rate_usd FLOAT64,
  source_channel STRING, source_file STRING, batch_id STRING
)
PARTITION BY DATE_TRUNC(sale_date, MONTH)
CLUSTER BY market_id, account_id;
CREATE TABLE IF NOT EXISTS staging.rejected_records (
  batch_id STRING NOT NULL, file_hash STRING NOT NULL, source_file STRING, dataset STRING, row_number INT64,
  reason_codes STRING, payload STRING, rejected_at TIMESTAMP
);
-- Synthetic constant exchange rates: USD per one unit of local currency.
CREATE TABLE IF NOT EXISTS staging.fx_rates (
  currency_code STRING NOT NULL, fx_rate_usd FLOAT64 NOT NULL
);
