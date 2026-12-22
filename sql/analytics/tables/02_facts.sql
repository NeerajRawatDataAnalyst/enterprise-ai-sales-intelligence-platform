-- Grain: one sales transaction. net_sales_usd is the platform's definition of "revenue".
CREATE TABLE IF NOT EXISTS analytics.fact_sales (
  transaction_id STRING NOT NULL, sale_date DATE NOT NULL, product_id STRING NOT NULL, account_id STRING NOT NULL,
  distributor_id STRING NOT NULL, market_id STRING NOT NULL, promotion_id STRING, source_channel STRING,
  quantity INT64, unit_price_local FLOAT64, list_price_local FLOAT64, currency_code STRING, fx_rate_usd FLOAT64,
  gross_sales_usd FLOAT64, discount_usd FLOAT64, net_sales_usd FLOAT64, cost_usd FLOAT64, margin_usd FLOAT64,
  batch_id STRING, updated_at TIMESTAMP,
  PRIMARY KEY (transaction_id) NOT ENFORCED
)
PARTITION BY DATE_TRUNC(sale_date, MONTH)
CLUSTER BY market_id, account_id, product_id;
-- Grain: one market, category and month.
CREATE TABLE IF NOT EXISTS analytics.fact_sales_targets (
  market_id STRING NOT NULL, category STRING NOT NULL, target_month DATE NOT NULL, target_revenue_usd FLOAT64,
  PRIMARY KEY (market_id, category, target_month) NOT ENFORCED
)
PARTITION BY target_month
CLUSTER BY market_id;
-- Grain: one promotion (one market, one category, one date range).
CREATE TABLE IF NOT EXISTS analytics.fact_promotions (
  promotion_id STRING NOT NULL, promotion_name STRING, market_id STRING, category STRING, start_date DATE, end_date DATE,
  duration_days INT64, discount_pct FLOAT64, spend_usd FLOAT64,
  PRIMARY KEY (promotion_id) NOT ENFORCED
);
-- Grain: one product, market and month-end snapshot. Semi-additive: never sum on_hand_units over time.
CREATE TABLE IF NOT EXISTS analytics.fact_inventory (
  snapshot_date DATE NOT NULL, product_id STRING NOT NULL, market_id STRING NOT NULL, on_hand_units INT64,
  safety_stock_units INT64, below_safety_stock BOOL,
  PRIMARY KEY (snapshot_date, product_id, market_id) NOT ENFORCED
)
PARTITION BY snapshot_date
CLUSTER BY market_id, product_id;
