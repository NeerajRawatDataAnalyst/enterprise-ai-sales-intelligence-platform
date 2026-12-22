-- One row per transaction with dimension attributes. Every other sales view builds on this.
CREATE OR REPLACE VIEW analytics.v_sales_enriched AS
SELECT
  f.transaction_id, f.sale_date, DATE_TRUNC(f.sale_date, MONTH) AS sale_month,
  f.market_id, m.market_name, m.region, f.account_id, a.account_name, a.account_type,
  f.distributor_id, d.distributor_name, f.product_id, p.product_name, p.category, p.subcategory, p.brand,
  f.promotion_id, f.source_channel, f.quantity AS units, f.gross_sales_usd, f.discount_usd, f.net_sales_usd AS revenue_usd,
  f.cost_usd, f.margin_usd, f.unit_price_local * f.fx_rate_usd AS unit_price_usd, f.list_price_local * f.fx_rate_usd AS list_price_usd
FROM analytics.fact_sales f
JOIN analytics.dim_market m ON m.market_id = f.market_id
JOIN analytics.dim_account a ON a.account_id = f.account_id
JOIN analytics.dim_distributor d ON d.distributor_id = f.distributor_id
JOIN analytics.dim_product p ON p.product_id = f.product_id;

-- Months that hold sales; used as a spine so quiet months show as zero, not as gaps.
CREATE OR REPLACE VIEW analytics.v_months AS
SELECT DISTINCT d.month_start AS sale_month
FROM analytics.dim_date d
JOIN (SELECT MIN(sale_date) AS lo, MAX(sale_date) AS hi FROM analytics.fact_sales) b ON d.date_day BETWEEN b.lo AND b.hi;
