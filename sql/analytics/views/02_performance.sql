-- Grain: market, category, month. Actuals and targets are aggregated separately before joining,
-- so neither side can multiply the other.
CREATE OR REPLACE VIEW analytics.v_budget_vs_actual AS
SELECT
  COALESCE(a.sale_month, t.target_month) AS sale_month, COALESCE(a.market_id, t.market_id) AS market_id, m.market_name,
  COALESCE(a.category, t.category) AS category, COALESCE(a.revenue_usd, 0) AS revenue_usd, COALESCE(t.target_revenue_usd, 0) AS target_revenue_usd,
  COALESCE(a.revenue_usd, 0) - COALESCE(t.target_revenue_usd, 0) AS variance_usd,
  SAFE_DIVIDE(a.revenue_usd, t.target_revenue_usd) AS attainment
FROM (SELECT sale_month, market_id, category, SUM(revenue_usd) AS revenue_usd FROM analytics.v_sales_enriched GROUP BY sale_month, market_id, category) a
FULL OUTER JOIN analytics.fact_sales_targets t ON t.target_month = a.sale_month AND t.market_id = a.market_id AND t.category = a.category
JOIN analytics.dim_market m ON m.market_id = COALESCE(a.market_id, t.market_id);

-- Grain: market, month.
CREATE OR REPLACE VIEW analytics.v_market_revenue AS
SELECT
  x.*, LAG(x.revenue_usd) OVER (PARTITION BY x.market_id ORDER BY x.sale_month) AS previous_month_revenue_usd,
  SAFE_DIVIDE(x.revenue_usd, LAG(x.revenue_usd) OVER (PARTITION BY x.market_id ORDER BY x.sale_month)) - 1 AS growth_mom,
  SAFE_DIVIDE(x.revenue_usd, LAG(x.revenue_usd, 12) OVER (PARTITION BY x.market_id ORDER BY x.sale_month)) - 1 AS growth_yoy,
  SAFE_DIVIDE(x.revenue_usd, SUM(x.revenue_usd) OVER (PARTITION BY x.sale_month)) AS revenue_share
FROM (
  SELECT mo.sale_month, m.market_id, m.market_name, m.region, COALESCE(SUM(s.revenue_usd), 0) AS revenue_usd, COALESCE(SUM(s.units), 0) AS units,
    COALESCE(SUM(s.gross_sales_usd), 0) AS gross_sales_usd, COALESCE(SUM(s.discount_usd), 0) AS discount_usd,
    COALESCE(SUM(s.margin_usd), 0) AS margin_usd, COUNT(s.transaction_id) AS transactions
  FROM analytics.v_months mo
  CROSS JOIN analytics.dim_market m
  LEFT JOIN analytics.v_sales_enriched s ON s.sale_month = mo.sale_month AND s.market_id = m.market_id
  GROUP BY mo.sale_month, m.market_id, m.market_name, m.region
) x;

-- Grain: month. Company-level view for Looker Studio's executive page.
CREATE OR REPLACE VIEW analytics.v_executive_sales AS
SELECT
  r.sale_month, r.revenue_usd, r.units, r.transactions, r.discount_usd, r.margin_usd, t.target_revenue_usd,
  SAFE_DIVIDE(r.revenue_usd, t.target_revenue_usd) AS target_attainment, c.active_accounts,
  SAFE_DIVIDE(r.revenue_usd, LAG(r.revenue_usd) OVER (ORDER BY r.sale_month)) - 1 AS growth_mom,
  SAFE_DIVIDE(r.revenue_usd, LAG(r.revenue_usd, 12) OVER (ORDER BY r.sale_month)) - 1 AS growth_yoy
FROM (
  SELECT sale_month, SUM(revenue_usd) AS revenue_usd, SUM(units) AS units, SUM(transactions) AS transactions, SUM(discount_usd) AS discount_usd,
    SUM(margin_usd) AS margin_usd
  FROM analytics.v_market_revenue GROUP BY sale_month
) r
LEFT JOIN (SELECT target_month, SUM(target_revenue_usd) AS target_revenue_usd FROM analytics.fact_sales_targets GROUP BY target_month) t ON t.target_month = r.sale_month
LEFT JOIN (SELECT sale_month, COUNT(DISTINCT account_id) AS active_accounts FROM analytics.v_sales_enriched GROUP BY sale_month) c ON c.sale_month = r.sale_month;

-- Grain: account, month.
CREATE OR REPLACE VIEW analytics.v_account_performance AS
SELECT
  x.*, LAG(x.revenue_usd, 12) OVER (PARTITION BY x.account_id ORDER BY x.sale_month) AS revenue_same_month_last_year_usd,
  SAFE_DIVIDE(x.revenue_usd, LAG(x.revenue_usd, 12) OVER (PARTITION BY x.account_id ORDER BY x.sale_month)) - 1 AS growth_yoy
FROM (
  SELECT mo.sale_month, a.account_id, a.account_name, a.account_type, a.market_id, COALESCE(SUM(s.revenue_usd), 0) AS revenue_usd,
    COALESCE(SUM(s.units), 0) AS units, COALESCE(SUM(s.margin_usd), 0) AS margin_usd, COUNT(s.transaction_id) AS transactions
  FROM analytics.v_months mo
  CROSS JOIN analytics.dim_account a
  LEFT JOIN analytics.v_sales_enriched s ON s.sale_month = mo.sale_month AND s.account_id = a.account_id
  GROUP BY mo.sale_month, a.account_id, a.account_name, a.account_type, a.market_id
) x;

-- Grain: product, market, month.
CREATE OR REPLACE VIEW analytics.v_product_sales_trends AS
SELECT
  sale_month, market_id, product_id, product_name, category, subcategory, brand, SUM(revenue_usd) AS revenue_usd, SUM(units) AS units,
  SUM(discount_usd) AS discount_usd, SUM(margin_usd) AS margin_usd, SAFE_DIVIDE(SUM(revenue_usd), SUM(units)) AS average_selling_price_usd
FROM analytics.v_sales_enriched
GROUP BY sale_month, market_id, product_id, product_name, category, subcategory, brand;

-- Grain: distributor, month, with the distributor's market for context.
CREATE OR REPLACE VIEW analytics.v_distributor_performance AS
SELECT
  x.*, m.revenue_usd AS market_revenue_usd, SAFE_DIVIDE(x.revenue_usd, m.revenue_usd) AS share_of_market,
  SAFE_DIVIDE(x.revenue_usd, LAG(x.revenue_usd, 12) OVER (PARTITION BY x.distributor_id ORDER BY x.sale_month)) - 1 AS growth_yoy,
  m.growth_yoy AS market_growth_yoy
FROM (
  SELECT mo.sale_month, d.distributor_id, d.distributor_name, d.tier, d.market_id, COALESCE(SUM(s.revenue_usd), 0) AS revenue_usd,
    COALESCE(SUM(s.units), 0) AS units
  FROM analytics.v_months mo
  CROSS JOIN analytics.dim_distributor d
  LEFT JOIN analytics.v_sales_enriched s ON s.sale_month = mo.sale_month AND s.distributor_id = d.distributor_id
  GROUP BY mo.sale_month, d.distributor_id, d.distributor_name, d.tier, d.market_id
) x
JOIN analytics.v_market_revenue m ON m.market_id = x.market_id AND m.sale_month = x.sale_month;
