MERGE analytics.dim_market t USING staging.markets s ON t.market_id = s.market_id
WHEN MATCHED THEN UPDATE SET market_name = s.market_name, region = s.region, currency_code = s.currency_code
WHEN NOT MATCHED THEN INSERT (market_id, market_name, region, currency_code) VALUES (s.market_id, s.market_name, s.region, s.currency_code);

MERGE analytics.dim_distributor t USING staging.distributors s ON t.distributor_id = s.distributor_id
WHEN MATCHED THEN UPDATE SET distributor_name = s.distributor_name, market_id = s.market_id, tier = s.tier
WHEN NOT MATCHED THEN INSERT (distributor_id, distributor_name, market_id, tier) VALUES (s.distributor_id, s.distributor_name, s.market_id, s.tier);

MERGE analytics.dim_product t USING staging.products s ON t.product_id = s.product_id
WHEN MATCHED THEN UPDATE SET product_name = s.product_name, category = s.category, subcategory = s.subcategory, brand = s.brand,
  pack_size = s.pack_size, standard_cost_usd = s.standard_cost_usd
WHEN NOT MATCHED THEN INSERT (product_id, product_name, category, subcategory, brand, pack_size, standard_cost_usd)
  VALUES (s.product_id, s.product_name, s.category, s.subcategory, s.brand, s.pack_size, s.standard_cost_usd);

MERGE analytics.dim_account t USING staging.accounts s ON t.account_id = s.account_id
WHEN MATCHED THEN UPDATE SET account_name = s.account_name, account_type = s.account_type, market_id = s.market_id, distributor_id = s.distributor_id
WHEN NOT MATCHED THEN INSERT (account_id, account_name, account_type, market_id, distributor_id)
  VALUES (s.account_id, s.account_name, s.account_type, s.market_id, s.distributor_id);

MERGE analytics.dim_price_list t USING staging.pricing s
ON t.product_id = s.product_id AND t.market_id = s.market_id AND t.effective_from = s.effective_from
WHEN MATCHED THEN UPDATE SET list_price_local = s.list_price_local, currency_code = s.currency_code
WHEN NOT MATCHED THEN INSERT (product_id, market_id, effective_from, list_price_local, currency_code)
  VALUES (s.product_id, s.market_id, s.effective_from, s.list_price_local, s.currency_code);
