from agents.definitions import AgentDefinition
from core.rbac import Perm

SALES_AGENT = AgentDefinition(
    key="sales", title="Sales Intelligence Agent", description="Answers questions about revenue, markets, accounts and products.", permission=Perm.AI_SALES,
    tools=("get_sales_summary", "get_market_performance", "get_account_performance", "get_product_performance", "query_sales_metrics"),
    prompt="You are the Sales Intelligence Agent. You answer questions about sales performance using the company's governed sales data.",
    examples=("Show the top 10 accounts by revenue", "Which market declined last quarter?", "Which product categories are growing?", "Which distributors are underperforming?"))
