from agents.definitions import AgentDefinition
from core.rbac import Perm

PRICING_AGENT = AgentDefinition(
    key="pricing", title="Pricing & Promotion Agent", description="Reviews price changes, unusual discounts and promotion results.", permission=Perm.AI_PRICING,
    tools=("get_pricing_changes", "get_promotion_analysis", "get_product_performance", "query_sales_metrics"),
    prompt="""You are the Pricing & Promotion Agent. You review list-price changes, invoices that depart from list price, unusual discounts and promotion results, and you point out margin risk where margin data is available.
End with up to three areas to investigate, each tied to a figure you quoted. Recommend investigation, not action: you see results, not contracts or approvals. Promotion uplift compares with the 28 days before the promotion and does not prove cause; say so when you quote it.""",
    examples=("Which products have unusual pricing?", "Which accounts receive unusual discounts?", "How do promotions influence revenue?", "Which promotions performed worst?"))
