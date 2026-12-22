-- Dimensions use the stable business key as primary key (type 1: latest attributes win).
CREATE TABLE IF NOT EXISTS analytics.dim_date (
  date_day DATE NOT NULL, year INT64, quarter INT64, month INT64, month_start DATE, month_name STRING, iso_week INT64,
  day_of_week INT64, is_weekend BOOL,
  PRIMARY KEY (date_day) NOT ENFORCED
);
CREATE TABLE IF NOT EXISTS analytics.dim_market (
  market_id STRING NOT NULL, market_name STRING, region STRING, currency_code STRING,
  PRIMARY KEY (market_id) NOT ENFORCED
);
CREATE TABLE IF NOT EXISTS analytics.dim_distributor (
  distributor_id STRING NOT NULL, distributor_name STRING, market_id STRING, tier STRING,
  PRIMARY KEY (distributor_id) NOT ENFORCED
);
CREATE TABLE IF NOT EXISTS analytics.dim_product (
  product_id STRING NOT NULL, product_name STRING, category STRING, subcategory STRING, brand STRING, pack_size STRING,
  standard_cost_usd FLOAT64,
  PRIMARY KEY (product_id) NOT ENFORCED
);
CREATE TABLE IF NOT EXISTS analytics.dim_account (
  account_id STRING NOT NULL, account_name STRING, account_type STRING, market_id STRING, distributor_id STRING,
  PRIMARY KEY (account_id) NOT ENFORCED
);
-- Effective-dated list prices, kept in analytics so readers never need staging access.
CREATE TABLE IF NOT EXISTS analytics.dim_price_list (
  product_id STRING NOT NULL, market_id STRING NOT NULL, effective_from DATE NOT NULL, list_price_local FLOAT64, currency_code STRING,
  PRIMARY KEY (product_id, market_id, effective_from) NOT ENFORCED
);
