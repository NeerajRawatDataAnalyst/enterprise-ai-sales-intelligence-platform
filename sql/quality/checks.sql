-- Each statement returns one row: check_name, failures. Zero failures = pass.
SELECT 'fact_sales_primary_key_unique' AS check_name, COUNT(*) - COUNT(DISTINCT transaction_id) AS failures FROM analytics.fact_sales;
SELECT 'dim_product_primary_key_unique' AS check_name, COUNT(*) - COUNT(DISTINCT product_id) AS failures FROM analytics.dim_product;
SELECT 'fact_sales_foreign_keys_resolve' AS check_name, COUNTIF(p.product_id IS NULL OR a.account_id IS NULL OR d.distributor_id IS NULL OR m.market_id IS NULL) AS failures
FROM analytics.fact_sales f
LEFT JOIN analytics.dim_product p ON p.product_id = f.product_id
LEFT JOIN analytics.dim_account a ON a.account_id = f.account_id
LEFT JOIN analytics.dim_distributor d ON d.distributor_id = f.distributor_id
LEFT JOIN analytics.dim_market m ON m.market_id = f.market_id;
SELECT 'staging_and_fact_row_counts_match' AS check_name, ABS((SELECT COUNT(*) FROM staging.sales) - (SELECT COUNT(*) FROM analytics.fact_sales)) AS failures;
SELECT 'fact_sales_amounts_consistent' AS check_name, COUNTIF(quantity <= 0 OR gross_sales_usd < 0 OR ABS(gross_sales_usd - discount_usd - net_sales_usd) > 0.01) AS failures FROM analytics.fact_sales;
SELECT 'sales_have_a_list_price' AS check_name, COUNTIF(list_price_local IS NULL) AS failures FROM analytics.fact_sales;
SELECT 'budget_view_does_not_double_count' AS check_name,
  CAST(ABS(ROUND((SELECT COALESCE(SUM(revenue_usd), 0) FROM analytics.v_budget_vs_actual) - (SELECT COALESCE(SUM(net_sales_usd), 0) FROM analytics.fact_sales), 0)) AS INT64) AS failures;
SELECT 'market_view_does_not_double_count' AS check_name,
  CAST(ABS(ROUND((SELECT COALESCE(SUM(revenue_usd), 0) FROM analytics.v_market_revenue) - (SELECT COALESCE(SUM(net_sales_usd), 0) FROM analytics.fact_sales), 0)) AS INT64) AS failures;
SELECT 'product_categories_standardised' AS check_name, COUNTIF(category NOT IN ('Beverages', 'Snacks', 'Personal Care', 'Household', 'Dairy & Chilled', 'Health & Wellness')) AS failures FROM analytics.dim_product;
