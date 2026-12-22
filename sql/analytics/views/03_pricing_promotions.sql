-- Grain: promotion. Baseline = average daily revenue for the same market and category in the
-- 28 days before the start, ignoring sales tagged to another promotion. Observational, not causal.
CREATE OR REPLACE VIEW analytics.v_promotional_performance AS
SELECT
  y.*, SAFE_DIVIDE(y.promo_daily_revenue_usd, y.baseline_daily_revenue_usd) - 1 AS revenue_uplift,
  SAFE_DIVIDE(y.promo_daily_units, y.baseline_daily_units) - 1 AS unit_uplift,
  (y.promo_daily_revenue_usd - y.baseline_daily_revenue_usd) * y.duration_days AS incremental_revenue_usd,
  (y.promo_daily_margin_usd - y.baseline_daily_margin_usd) * y.duration_days - y.spend_usd AS net_margin_impact_usd
FROM (
  SELECT
    p.promotion_id, p.promotion_name, p.market_id, p.category, p.start_date, p.end_date, p.duration_days, p.discount_pct, p.spend_usd,
    SUM(CASE WHEN s.promotion_id = p.promotion_id THEN s.revenue_usd ELSE 0 END) AS promo_revenue_usd,
    SAFE_DIVIDE(SUM(CASE WHEN s.promotion_id = p.promotion_id THEN s.revenue_usd ELSE 0 END), p.duration_days) AS promo_daily_revenue_usd,
    SAFE_DIVIDE(SUM(CASE WHEN s.promotion_id = p.promotion_id THEN s.units ELSE 0 END), p.duration_days) AS promo_daily_units,
    SAFE_DIVIDE(SUM(CASE WHEN s.promotion_id = p.promotion_id THEN s.margin_usd ELSE 0 END), p.duration_days) AS promo_daily_margin_usd,
    SUM(CASE WHEN s.sale_date < p.start_date AND s.promotion_id IS NULL THEN s.revenue_usd ELSE 0 END) / 28 AS baseline_daily_revenue_usd,
    SUM(CASE WHEN s.sale_date < p.start_date AND s.promotion_id IS NULL THEN s.units ELSE 0 END) / 28 AS baseline_daily_units,
    SUM(CASE WHEN s.sale_date < p.start_date AND s.promotion_id IS NULL THEN s.margin_usd ELSE 0 END) / 28 AS baseline_daily_margin_usd
  FROM analytics.fact_promotions p
  LEFT JOIN analytics.v_sales_enriched s ON s.market_id = p.market_id AND s.category = p.category
    AND s.sale_date BETWEEN DATE_SUB(p.start_date, INTERVAL 28 DAY) AND p.end_date
  GROUP BY p.promotion_id, p.promotion_name, p.market_id, p.category, p.start_date, p.end_date, p.duration_days, p.discount_pct, p.spend_usd
) y;

-- Grain: product, market, month. price_to_list compares the invoiced unit price (before discount) with list.
CREATE OR REPLACE VIEW analytics.v_pricing_discounts AS
SELECT
  sale_month, market_id, product_id, product_name, category, SUM(units) AS units, COUNT(*) AS transactions, SUM(revenue_usd) AS revenue_usd,
  SAFE_DIVIDE(SUM(gross_sales_usd), SUM(units)) AS average_invoice_price_usd,
  SAFE_DIVIDE(SUM(list_price_usd * units), SUM(units)) AS average_list_price_usd,
  SAFE_DIVIDE(SUM(gross_sales_usd), SUM(list_price_usd * units)) AS price_to_list,
  SAFE_DIVIDE(SUM(discount_usd), SUM(gross_sales_usd)) AS discount_rate,
  SAFE_DIVIDE(SUM(margin_usd), SUM(revenue_usd)) AS margin_rate
FROM analytics.v_sales_enriched
GROUP BY sale_month, market_id, product_id, product_name, category;

-- Grain: one list-price change.
CREATE OR REPLACE VIEW analytics.v_price_changes AS
SELECT z.product_id, p.product_name, p.category, z.market_id, z.effective_from, z.previous_price_local, z.list_price_local, z.currency_code,
  SAFE_DIVIDE(z.list_price_local, z.previous_price_local) - 1 AS price_change
FROM (
  SELECT product_id, market_id, effective_from, list_price_local, currency_code,
    LAG(list_price_local) OVER (PARTITION BY product_id, market_id ORDER BY effective_from) AS previous_price_local
  FROM analytics.dim_price_list
) z
JOIN analytics.dim_product p ON p.product_id = z.product_id
WHERE z.previous_price_local IS NOT NULL;
