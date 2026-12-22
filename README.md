# Enterprise AI Sales Intelligence Platform

A sales portal that turns messy sales files into trusted dashboards, and lets people ask questions of the data in plain English.

[![Checks](https://img.shields.io/github/actions/workflow/status/NeerajRawatDataAnalyst/enterprise-ai-sales-intelligence-platform/deploy.yml?branch=main&label=checks)](https://github.com/NeerajRawatDataAnalyst/enterprise-ai-sales-intelligence-platform/actions)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React_19-20232A?logo=react)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![BigQuery](https://img.shields.io/badge/BigQuery_SQL-669DF6?logo=googlebigquery&logoColor=white)
![Claude](https://img.shields.io/badge/Claude_%2B_MCP-D97757?logo=anthropic&logoColor=white)
![Terraform](https://img.shields.io/badge/Terraform-844FBA?logo=terraform&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-green)](LICENSE)

![Executive dashboard with revenue, target, accounts and margin](screenshots/dashboard-cover.png)

> **Portfolio project.** The company is fictional and all data is synthetic. The platform runs locally and in containers. The Google Cloud setup is written as code but **has not been deployed**, and the Claude agents have been tested with a mocked API only. See [what is verified](#what-is-verified).

## Summary

**The problem.** A consumer goods distributor sells through 25 partners in 8 countries. Sales arrive in different file layouts, with duplicates, missing codes and mixed currencies. Leaders wait for spreadsheets, and pricing errors surface after the month has closed.

**What it does.** The platform checks and loads those files, shows the results in dashboards, and answers questions with AI agents whose figures are checked against the data.

**Who it is for.** Leadership, sales managers, analysts and administrators. Each sees only what their role and markets allow.

## Key capabilities

- **Dashboards** for company, sales, account and product performance, with shared filters and period comparison.
- **Data pipeline** that validates every row, records why a row was refused, and never loads a file twice.
- **Three AI agents** for sales questions, weekly reports, and pricing and promotions.
- **Access control** by role and market, enforced in the API and again in the data layer.
- **Cloud deployment as code** for BigQuery, Cloud Run and Cloud Storage, with gradual release and rollback.

## Architecture

```mermaid
flowchart TB
  subgraph FE["Frontend"]
    direction LR
    ui["React portal"] ~~~ menu["Pages and menu<br/>by role"] ~~~ sso["Google Workspace<br/>sign-in"]
  end
  subgraph BE["API: FastAPI"]
    direction LR
    auth["Sessions"] ~~~ perm["Permission checks"] ~~~ svc["Business services"]
  end
  subgraph AI["AI layer"]
    direction LR
    agents["Three agents"] ~~~ tools["Read-only<br/>MCP tools"] ~~~ claude["Claude<br/>Anthropic API"]
  end
  subgraph DL["Controlled data access"]
    direction LR
    q["Fixed queries"] ~~~ scope["Market limits and<br/>margin rules"] ~~~ guard["SQL guard"]
  end
  subgraph WH["Warehouse: star schema and views"]
    direction LR
    duck[("DuckDB<br/>local")] ~~~ bq[("BigQuery")]
  end
  subgraph DE["Data engineering"]
    direction LR
    files["CSV and Excel"] --> check["Validate"] --> clean["Transform"] --> load["Load"]
  end
  subgraph OPS["DevOps"]
    direction LR
    gha["GitHub Actions<br/>checks"] ~~~ docker["Docker images"] ~~~ tf["Terraform"]
  end
  subgraph GCP["Google Cloud"]
    direction LR
    run["Cloud Run"] ~~~ gcs["Cloud Storage"] ~~~ iam["IAM"] ~~~ sec["Secret Manager"]
  end

  FE --> BE
  BE -->|questions| AI
  BE -->|dashboards| DL
  AI --> DL
  DL --> WH
  WH ---|filled by| DE
  DE ~~~ OPS
  OPS -.->|not deployed yet| GCP

  classDef built fill:#e6f4ea,stroke:#1e8e3e,color:#0b3d1a
  classDef planned fill:#fff4e0,stroke:#e08a00,color:#5c3a00,stroke-dasharray:5 4
  classDef layer fill:#8882,stroke:#8888
  class ui,menu,auth,perm,svc,agents,tools,q,scope,guard,duck,files,check,clean,load,gha,docker built
  class sso,claude,bq,tf,run,gcs,iam,sec planned
  class FE,BE,AI,DL,WH,DE,OPS,GCP layer
```

**Green, solid:** runs today, locally or in CI. **Orange, dashed:** the code is written and tested with mocks, but has never run against the real service.

More detail: [architecture and design decisions](docs/architecture.md) · [data model and KPI definitions](docs/data-model.md)

## Dashboard gallery

Captured from the running application by the browser tests, using synthetic data.

| | |
|---|---|
| **Executive**<br/>![Executive dashboard](screenshots/01-executive-overview.png) | **Sales**<br/>![Sales analytics](screenshots/02-sales-analytics.png) |
| **Accounts**<br/>![Account analytics](screenshots/03-account-analytics.png) | **Products**<br/>![Product analytics](screenshots/04-product-analytics.png) |
| **AI assistant** (offline mode)<br/>![AI assistant](screenshots/05-ai-assistant.png) | **Pipeline monitoring**<br/>![Pipeline monitoring](screenshots/06-pipeline-monitoring.png) |
| **Data upload**<br/>![Data upload](screenshots/07-data-upload.png) | **Administration**<br/>![Roles and permissions](screenshots/08-administration.png) |

Also: [sign-in](screenshots/09-sign-in.png), [weekly report](screenshots/10-weekly-report.png) and [phone layout](screenshots/11-mobile.png).

## AI agents and MCP

| Agent | Example question |
|---|---|
| Sales Intelligence | Which market declined last quarter? |
| Automated Reporting | Which accounts need management attention? |
| Pricing & Promotion | Which products have unusual pricing? |

The agents reach data only through seven read-only tools, served over the Model Context Protocol (MCP).

- **The model never writes SQL** and never holds a database credential.
- **Tools run with the user's own permissions**, so a cleverly worded question cannot widen access.
- **Every figure is checked** against the query results. A figure that does not match triggers one correction, then a visible warning.
- **Each answer lists its sources**, so a reader can open the query and its result.

Without a Claude credential the assistant runs in **offline mode**: keyword rules choose the query and templates word the answer. It is labelled on screen and is not AI.

## Data engineering

```mermaid
flowchart LR
  f["80 files<br/>206,013 rows"] --> v{"Valid?"}
  v -->|"1,050 rows"| r["Refused,<br/>with the reason"]
  v -->|"803 rows"| d["Duplicates removed"]
  v -->|"204,160 rows"| s["Star schema"] --> q["9 quality checks"] --> a["Dashboards and agents"]
```

These are the results of a real local run on 22 December 2026. The generator plants the defects on purpose, and a test confirms that the pipeline finds exactly that many. [Testing](docs/testing.md#data-load-evidence) has the breakdown by reason.

The pipeline reads three sales layouts (CSV and Excel), checks columns, dates, numbers, currencies and codes, and converts to US dollars. Running it again loaded nothing, as intended.

## Security

- Google Workspace sign-in with a domain check, plus a register of approved users.
- Signed sessions that end at once when a role changes.
- Four roles, with optional market limits, checked on the server.
- Fixed, parameterised queries and an SQL guard.
- An audit log of sign-ins, refusals, questions and tool calls.
- No secrets in the code or in Terraform state.

This is a design with tests, not a certified or independently reviewed system. [Security](docs/security.md) lists the controls and known limits.

## Run it locally

You need Python 3.12+ and Node 22+. No cloud account or API key is needed.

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

Open http://localhost:5173 and choose a demo user. Only one process can use the local database, so stop the API before running the pipeline from a terminal, or start the pipeline from the portal.

**With Docker:** `docker compose up --build`, then open http://localhost:8080.

**With Claude:** run `ant auth login` and set `AI_MODE=claude`, or set `ANTHROPIC_API_KEY`. Settings go in `.env`, copied from [.env.example](.env.example). Usage is billed to your Anthropic account.

## What is verified

| Component | Status | Evidence |
|---|---|---|
| Local application | **Verified** | All pages, filters, upload and reports pass browser tests |
| Docker | **Verified in CI** | Both images are built, started together and browser-tested on GitHub Actions |
| CI checks | **Verified** | Tests, linting, security and secret scans run on every push |
| MCP server | **Verified locally** | Tool calls in process and over HTTP on localhost |
| Claude API | **Mocked** | Real SDK, simulated replies. Answer quality is not measured |
| Google sign-in | **Mocked** | Token checks tested with a local signing key. Needs an OAuth client |
| BigQuery and Cloud Storage | **Mocked** | Same SQL runs on DuckDB. Needs a Google Cloud project |
| Terraform | **Mocked** | Validates and plans against a simulated provider |
| Cloud Run and automatic deployment | **Not run** | Needs a Google Cloud project |

## Testing

| Suite | Result on 22 December 2026 |
|---|---|
| Python unit and integration tests | 146 passed, 2 live tests skipped |
| Frontend component tests | 18 passed |
| Browser tests | 5 passed |
| Terraform tests | 3 passed |

```powershell
pytest
```

```powershell
npm --prefix frontend test
```

[Testing](docs/testing.md) says which tests use mocks and how to run the live ones.

## Deployment

The [deployment guide](docs/deployment.md) covers the Google Cloud project, BigQuery, Cloud Storage, access, secrets, Cloud Run, Google sign-in and GitHub Actions. It has not been followed end to end yet, so treat the first deployment as a test.

## Known limitations

- BigQuery, Cloud Run, Google sign-in and live Claude answers are untested against the real services.
- Exchange rates are fixed, and all growth patterns are invented.
- Promotion uplift compares before and during. It does not prove cause.
- The figure check covers numbers, not the reasoning around them.
- [Looker Studio](docs/looker-studio.md) is a setup guide only, and would not apply the portal's roles.

## Future enhancements

- Deploy to a test project and run the live tests.
- Measure answer quality with a fixed set of questions.
- Add BigQuery row-level security as a third layer.
- Use live exchange rates.
- Send the weekly report by email, and alert on low stock.

## Documentation

[Architecture](docs/architecture.md) · [Data model](docs/data-model.md) · [Security](docs/security.md) · [Testing](docs/testing.md) · [Deployment](docs/deployment.md) · [User guide](docs/user-guide.md) · [Demo walkthrough](docs/demo-walkthrough.md)
