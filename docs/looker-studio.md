# Looker Studio

**Status: needs your setup.** Looker Studio reads BigQuery, and its dashboards are built in Google's editor, so none has been created. The views it needs are defined in `sql/analytics/views`.

## Connect

1. Complete [deployment.md](deployment.md) up to *Load data*.
2. Give a Google group access: **BigQuery Data Viewer** on `sip_analytics`, and **BigQuery Job User** on the project.
3. In Looker Studio choose **Create > Data source > BigQuery**, pick the project, `sip_analytics`, and a view below.
4. Set credentials to **Viewer's credentials**, so people without BigQuery access see nothing.

To open a new report on a view directly, replace `PROJECT`:

```
https://lookerstudio.google.com/reporting/create?ds.ds0.connector=bigQuery&ds.ds0.type=TABLE&ds.ds0.projectId=PROJECT&ds.ds0.datasetId=sip_analytics&ds.ds0.tableId=v_executive_sales
```

## Suggested pages

| Page | View | Charts |
|---|---|---|
| Executive | `v_executive_sales` | Scorecards for revenue, target and active accounts; monthly line |
| Markets | `v_market_revenue`, `v_budget_vs_actual` | Bars by market, line by month, target table |
| Accounts | `v_account_performance` | Table by revenue with year-on-year growth |
| Products and pricing | `v_product_sales_trends`, `v_pricing_discounts` | Category bars, discount trend |

Calculate rates from sums, for example `SUM(revenue_usd) / SUM(target_revenue_usd)`. Averaging a rate column gives wrong totals.

## Access

The portal's roles and market limits do not apply here, and these views include margin. Share Looker Studio only with people who may see all markets and margin, or create narrower views for others.
