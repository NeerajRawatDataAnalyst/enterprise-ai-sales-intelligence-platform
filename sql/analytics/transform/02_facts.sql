-- Incremental: only this batch's sales, unless master data changed (@full_refresh).
-- ROW_NUMBER guarantees one output row per transaction even if promotions were to overlap.
-- cost_index: landed cost scales with the market's price level (average local list price over base price).
MERGE analytics.fact_sales t USING (
  SELECT * EXCEPT (rn) FROM (
    SELECT
      s.transaction_id, s.sale_date, s.product_id, s.account_id, s.distributor_id, s.market_id, pr.promotion_id, s.source_channel,
      s.quantity, s.unit_price_local, pl.list_price_local, s.currency_code, s.fx_rate_usd,
      ROUND(s.quantity * s.unit_price_local * s.fx_rate_usd, 4) AS gross_sales_usd,
      ROUND(s.quantity * s.unit_price_local * s.fx_rate_usd * s.discount_pct, 4) AS discount_usd,
      ROUND(s.quantity * s.unit_price_local * s.fx_rate_usd * (1 - s.discount_pct), 4) AS net_sales_usd,
      ROUND(s.quantity * p.standard_cost_usd * ci.cost_index, 4) AS cost_usd,
      s.batch_id,
      ROW_NUMBER() OVER (PARTITION BY s.transaction_id ORDER BY pr.promotion_id, pl.effective_from DESC) AS rn
    FROM staging.sales s
    JOIN staging.products p ON p.product_id = s.product_id
    LEFT JOIN (
      SELECT pc.market_id, AVG(pc.list_price_local * fx.fx_rate_usd / pb.base_price_usd) AS cost_index
      FROM staging.pricing pc
      JOIN staging.products pb ON pb.product_id = pc.product_id
      JOIN staging.fx_rates fx ON fx.currency_code = pc.currency_code
      GROUP BY pc.market_id
    ) ci ON ci.market_id = s.market_id
    LEFT JOIN (
      SELECT product_id, market_id, effective_from, list_price_local,
        LEAD(effective_from) OVER (PARTITION BY product_id, market_id ORDER BY effective_from) AS next_from
      FROM staging.pricing
    ) pl ON pl.product_id = s.product_id AND pl.market_id = s.market_id
      AND s.sale_date >= pl.effective_from AND (pl.next_from IS NULL OR s.sale_date < pl.next_from)
    LEFT JOIN staging.promotions pr ON pr.market_id = s.market_id AND pr.category = p.category
      AND s.sale_date BETWEEN pr.start_date AND pr.end_date
    WHERE @full_refresh OR s.batch_id = @batch_id
  ) ranked WHERE rn = 1
) s ON t.transaction_id = s.transaction_id
WHEN MATCHED THEN UPDATE SET promotion_id = s.promotion_id, list_price_local = s.list_price_local, cost_usd = s.cost_usd,
  margin_usd = ROUND(s.net_sales_usd - s.cost_usd, 4), updated_at = CURRENT_TIMESTAMP()
WHEN NOT MATCHED THEN INSERT (transaction_id, sale_date, product_id, account_id, distributor_id, market_id, promotion_id, source_channel, quantity,
  unit_price_local, list_price_local, currency_code, fx_rate_usd, gross_sales_usd, discount_usd, net_sales_usd, cost_usd, margin_usd, batch_id, updated_at)
VALUES (s.transaction_id, s.sale_date, s.product_id, s.account_id, s.distributor_id, s.market_id, s.promotion_id, s.source_channel, s.quantity,
  s.unit_price_local, s.list_price_local, s.currency_code, s.fx_rate_usd, s.gross_sales_usd, s.discount_usd, s.net_sales_usd, s.cost_usd,
  ROUND(s.net_sales_usd - s.cost_usd, 4), s.batch_id, CURRENT_TIMESTAMP());

MERGE analytics.fact_sales_targets t USING staging.sales_targets s
ON t.market_id = s.market_id AND t.category = s.category AND t.target_month = s.target_month
WHEN MATCHED THEN UPDATE SET target_revenue_usd = s.target_revenue_usd
WHEN NOT MATCHED THEN INSERT (market_id, category, target_month, target_revenue_usd) VALUES (s.market_id, s.category, s.target_month, s.target_revenue_usd);

MERGE analytics.fact_promotions t USING staging.promotions s ON t.promotion_id = s.promotion_id
WHEN MATCHED THEN UPDATE SET promotion_name = s.promotion_name, market_id = s.market_id, category = s.category, start_date = s.start_date,
  end_date = s.end_date, duration_days = DATE_DIFF(s.end_date, s.start_date, DAY) + 1, discount_pct = s.discount_pct, spend_usd = s.spend_usd
WHEN NOT MATCHED THEN INSERT (promotion_id, promotion_name, market_id, category, start_date, end_date, duration_days, discount_pct, spend_usd)
  VALUES (s.promotion_id, s.promotion_name, s.market_id, s.category, s.start_date, s.end_date, DATE_DIFF(s.end_date, s.start_date, DAY) + 1, s.discount_pct, s.spend_usd);

MERGE analytics.fact_inventory t USING staging.inventory s
ON t.snapshot_date = s.snapshot_date AND t.product_id = s.product_id AND t.market_id = s.market_id
WHEN MATCHED THEN UPDATE SET on_hand_units = s.on_hand_units, safety_stock_units = s.safety_stock_units, below_safety_stock = s.on_hand_units < s.safety_stock_units
WHEN NOT MATCHED THEN INSERT (snapshot_date, product_id, market_id, on_hand_units, safety_stock_units, below_safety_stock)
  VALUES (s.snapshot_date, s.product_id, s.market_id, s.on_hand_units, s.safety_stock_units, s.on_hand_units < s.safety_stock_units);
