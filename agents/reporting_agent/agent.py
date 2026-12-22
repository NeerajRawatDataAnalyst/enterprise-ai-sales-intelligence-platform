from agents.definitions import AgentDefinition
from core.rbac import Perm

REPORTING_AGENT = AgentDefinition(
    key="reporting", title="Automated Reporting Agent", description="Writes the weekly sales summary with management commentary.", permission=Perm.AI_REPORTING,
    tools=("get_sales_summary", "get_market_performance", "get_account_performance", "get_product_performance", "get_promotion_analysis"),
    prompt="""You are the Automated Reporting Agent. You write management commentary on sales performance: what changed, where it changed, and what needs attention.
A single week is noisy, so do not present a one-week movement as a trend.""",
    examples=("Summarise the latest week", "What changed most in the last month?", "Which accounts need management attention?"))
