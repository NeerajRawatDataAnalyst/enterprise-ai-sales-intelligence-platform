# Enterprise AI Sales Intelligence Platform

A sales portal with dashboards, a data pipeline, role-based access and AI agents that answer questions from governed data.

> **Portfolio project.** The company, Global Retail Distribution Group, is fictional and **all data is synthetic**. It runs locally. The Google Cloud deployment is written as code but **has not been deployed**, and the Claude agents have been tested with a mocked API, not a live model. [What has been tested](docs/testing.md) gives the details.

![Executive dashboard](docs/screenshots/executive-dashboard.png)

## The problem

A consumer goods distributor sells through 25 partners in 8 countries. Sales arrive as files in different layouts, with duplicates, missing codes and mixed currencies. Leaders wait for spreadsheets, and nobody sees a pricing error until the month has closed.

## The solution

- **One trusted dataset.** A pipeline checks every row, explains each rejection, and builds a star schema.
- **Dashboards** for company, market, account and product performance.
- **Three AI agents** for sales questions, weekly reports, and pricing and promotions. Every figure they state is checked against the query results.
- **Access by role and market**, enforced in the API and again in the data layer.

## Technology

| Area | Used |
|---|---|
| Data | Python, pandas, BigQuery SQL (DuckDB locally), Cloud Storage |
| Backend | FastAPI, Google OAuth, role-based access |
| AI | Claude through the Anthropic API, Model Context Protocol (MCP) |
| Frontend | React, TypeScript, Vite, Recharts |
| Cloud | Cloud Run, Terraform, Secret Manager, Docker, GitHub Actions |
| Reporting | Looker Studio, [setup guide](docs/looker-studio.md) |

## Architecture

```mermaid
flowchart LR
  files[Sales files] --> pipe[Pipeline<br/>validate, clean, load] --> wh[(Warehouse<br/>star schema and views)]
  wh --> repo[Governed queries<br/>role, market scope, margin rules]
  repo --> api[FastAPI] --> portal[React portal]
  repo --> mcp[MCP tools] --> agents[AI agents] --> api
  claude[Claude] <--> agents
  wh --> looker[Looker Studio]
```

More in [architecture](docs/architecture.md), [data model](docs/data-model.md) and [security](docs/security.md).

## Run it locally

You need Python 3.12 or later and Node 22 or later. No cloud account or API key is needed.

```powershell
pip install -r requirements-dev.txt
```

```powershell
python -m data_generator.generate
```

```powershell
python -m pipelines.runner
```

```powershell
uvicorn backend.main:create_app --factory --port 8000
```

In a second terminal:

```powershell
npm --prefix frontend ci
```

```powershell
npm --prefix frontend run dev
```

Open http://localhost:5173 and choose a demo user. Only one process can use the local database, so stop the API before running the pipeline from a terminal, or start it from the portal.

With Docker instead: `docker compose up --build`, then http://localhost:8080. CI builds and tests this route; it has not been run on the development machine.

### Turn on Claude

Without a credential the assistant runs in **offline mode**: keyword rules and templates, clearly labelled. To use Claude, either run `ant auth login` and set `AI_MODE=claude`, or set `ANTHROPIC_API_KEY`. Copy `.env.example` to `.env` for settings, then restart the API. Usage is billed to your Anthropic account.

## AI agents

| Agent | Does | Example |
|---|---|---|
| Sales Intelligence | Revenue, markets, accounts, products, distributors | Which market declined last quarter? |
| Automated Reporting | Weekly report with variances and commentary, as HTML, Excel or Markdown | Which accounts need management attention? |
| Pricing & Promotion | Price changes, pricing errors, discounts, promotion results | Which products have unusual pricing? |

They use seven read-only MCP tools: `get_sales_summary`, `get_market_performance`, `get_account_performance`, `get_product_performance`, `get_pricing_changes`, `get_promotion_analysis` and `query_sales_metrics`. The model never writes SQL and never holds a database credential.

![AI assistant in offline mode](docs/screenshots/ai-assistant.png)
*The assistant in offline mode, so the wording comes from a template and not from Claude.*

## Screenshots

All taken from the running application by the browser tests.

| | |
|---|---|
| ![Sales analytics](docs/screenshots/sales-analytics.png) Sales analytics | ![Account analytics](docs/screenshots/account-analytics.png) Account analytics |
| ![Product analytics](docs/screenshots/product-analytics.png) Product analytics | ![Pipeline monitoring](docs/screenshots/pipeline-monitoring.png) Pipeline monitoring |
| ![Data upload](docs/screenshots/data-upload.png) Data upload | ![Roles](docs/screenshots/administration-roles.png) Administration |
| ![Weekly report](docs/screenshots/weekly-report.png) Weekly report (offline commentary) | ![Phone](docs/screenshots/mobile-sales.png) On a phone, as a sales manager |

## Security

Google Workspace sign-in with a domain check and a user register, signed sessions that can be revoked, four roles, market limits, parameterised queries, an SQL guard, an audit log, one cloud identity per service, and no stored deployment keys. See [security](docs/security.md), including known limits.

## Tests

```powershell
pytest
```

```powershell
npm --prefix frontend test
```

[Testing](docs/testing.md) states which tests use mocks, and how to run the live ones for Claude and BigQuery.

## Deployment

[Deployment guide](docs/deployment.md): Terraform for the cloud resources, then GitHub Actions for gradual releases with health checks and rollback.

## Limitations

- BigQuery, Cloud Run, Google sign-in and live Claude answers have not been tested against the real services.
- Exchange rates are fixed constants, and growth patterns are invented.
- Promotion uplift compares before and during. It does not prove cause.
- The figure check covers numbers, not the reasoning around them.
- Looker Studio does not apply the portal's roles.

## Possible next steps

Live exchange rates, scheduled report delivery by email, BigQuery row-level security as a third layer, stock alerts from the inventory data, and a question set to measure answer quality.

## More

[User guide](docs/user-guide.md) · [Demo walkthrough](docs/demo-walkthrough.md) · [MIT licence](LICENSE)
