export interface Me { email: string; name: string; role: string; markets: string[] | null; permissions: string[]; ai_mode: "claude" | "offline" }
export interface Market { market_id: string; market_name: string; region: string }
export interface FilterOptions { first_date: string; last_date: string; markets: Market[]; categories: string[] }
export interface PeriodInfo { start: string; end: string; comparison: "yoy" | "prior"; previous_start: string | null; previous_end: string | null; note: string | null }

interface Growth { revenue_usd: number; previous_revenue_usd: number | null; change_usd: number | null; growth: number | null }
// Margin fields are absent when the role may not see them, so they are optional everywhere.
export interface Summary extends Growth {
  period: PeriodInfo; units: number; units_growth: number | null; transactions: number; active_accounts: number; previous_active_accounts: number | null;
  discount_rate: number | null; average_selling_price_usd: number | null; target_revenue_usd: number | null; target_attainment: number | null; margin_rate?: number | null;
}
export interface Month { sale_month: string; revenue_usd: number; target_revenue_usd: number | null; same_month_last_year_usd: number | null; growth_mom: number | null; growth_yoy: number | null }
export interface MarketRow extends Growth, Market { units: number; share: number | null; target_attainment: number | null; margin_rate?: number | null }
export interface MarketMonth { sale_month: string; market_id: string; market_name: string; revenue_usd: number }
export interface Distributor extends Growth { distributor_id: string; distributor_name: string; market_id: string; market_growth: number | null; gap_to_market: number | null; underperforming: boolean }
export interface Account extends Growth { account_id: string; account_name: string; account_type: string; market_id: string; units: number; discount_rate: number | null; reasons?: string[] }
export interface AccountMonth { sale_month: string; account_name: string; revenue_usd: number; units: number; growth_yoy: number | null }
export interface Product extends Growth { product_id: string; product_name: string; category: string; brand: string; units: number; discount_rate: number | null; average_selling_price_usd: number | null; margin_rate?: number | null }
export interface CategoryRow extends Growth { category: string; units: number; discount_rate: number | null; average_selling_price_usd: number | null; margin_rate?: number | null }
export interface Promotion { promotion_id: string; promotion_name: string; market_id: string; category: string; start_date: string; end_date: string; discount_pct: number; spend_usd: number; revenue_uplift: number | null; incremental_revenue_usd: number | null }
export interface PromotionSummary { promotions: number; promotions_with_positive_uplift: number; spend_usd: number | null; incremental_revenue_usd: number | null; overall_uplift: number | null; method: string }
export interface PriceAnomaly { product_id: string; product_name: string; category: string; market_id: string; months_flagged: number; first_month: string; last_month: string; invoice_price_usd: number; list_price_usd: number; price_to_list: number; revenue_usd: number }
export interface PriceChange { product_id: string; product_name: string; category: string; market_id: string; effective_from: string; previous_price_local: number; list_price_local: number; currency_code: string; price_change: number }

export interface Executive { summary: Summary; monthly: Month[]; markets: MarketRow[]; top_products: Product[]; categories: CategoryRow[]; attention: Account[] }
export interface Sales { summary: Summary; monthly: Month[]; markets: MarketRow[]; market_trend: MarketMonth[]; categories: CategoryRow[]; distributors: Distributor[]; promotions: { summary: PromotionSummary; recent: Promotion[] } }
export interface Accounts { summary: Summary; top: Account[]; declining: Account[]; growing: Account[]; attention: Account[] }
export interface ProductMonth { sale_month: string; revenue_usd: number; units: number; average_selling_price_usd: number | null }
export interface Products { summary: Summary; monthly: ProductMonth[]; categories: CategoryRow[]; top: Product[]; price_anomalies: PriceAnomaly[]; price_changes: PriceChange[] }

export interface Agent { key: string; title: string; description: string; examples: string[]; tools: string[] }
export interface ToolCall { tool: string; args: Record<string, unknown>; ms: number; is_error: boolean; data: Record<string, unknown> }
export interface Answer { text: string; mode: "claude" | "offline"; model: string; grounding: { checked: number; unsupported: string[]; ok: boolean }; calls: ToolCall[] }
export interface ReportInfo { report_id: string; title: string; created_by: string; created_at: string; mode: string }
export interface Report { report_id: string; title: string; mode: string; markdown: string }

export interface UploadFormat { name: string; dataset: string; columns: string[] }
export interface UploadResult { file: string; accepted: boolean; error?: string; layout?: string; dataset?: string; rows?: number }
export interface Run {
  batch_id: string; trigger_source: string; status: string; started_at: string; finished_at: string | null; duration_seconds: number; files_processed: number; files_skipped: number; files_rejected: number;
  records_received: number; records_processed: number; records_rejected: number; records_duplicate: number; error: string | null;
}
export interface RunDetail {
  run: Run; errors: { dataset: string; reason_code: string; record_count: number }[]; checks: { check_name: string; passed: boolean; failures: number }[];
  files: { source_file: string; dataset: string; status: string; rows_received: number; detail: string | null }[]; rejected_sample: { source_file: string; row_number: number; reason_codes: string }[];
}
export interface PortalUser { email: string; display_name: string; role: string; markets: string; active: boolean; updated_by: string; updated_at: string }
export interface AuditRow { event_time: string; actor: string; role: string; action: string; target: string; outcome: string; detail: string }
