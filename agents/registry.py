from agents.pricing_agent.agent import PRICING_AGENT
from agents.reporting_agent.agent import REPORTING_AGENT
from agents.sales_agent.agent import SALES_AGENT

AGENTS = {a.key: a for a in (SALES_AGENT, REPORTING_AGENT, PRICING_AGENT)}
