# Architecture

Portfolio implementation using synthetic data. The company is fictional. The cloud design below is written as code but has not been deployed; see [testing.md](testing.md) for what has been run.

## System

```mermaid
flowchart LR
  user([Business user]) -->|Google sign-in| web[Portal<br/>React on Cloud Run]
  web -->|/api, same origin| api[API<br/>FastAPI on Cloud Run]
  api -->|tool calls with a user token| mcp[MCP server<br/>private Cloud Run]
  api <-->|messages and tool requests| claude[Claude<br/>Anthropic API]
  api -->|governed queries| bq[(BigQuery<br/>analytics)]
  mcp -->|governed queries| bq
  api -->|uploads| gcs[(Cloud Storage<br/>landing)]
  sched[Cloud Scheduler] --> job[Pipeline<br/>Cloud Run job]
  api -->|run now| job
  gcs --> job --> bq
  bq --> looker[Looker Studio]
```

Locally the same code runs with DuckDB instead of BigQuery, a folder instead of Cloud Storage, and the MCP server inside the API process.

The [README diagram](../README.md#architecture) marks which parts run today and which are only written.

| Layer | Runs today | Written, never run against the real service |
|---|---|---|
| Frontend | React portal, demo sign-in, menu by role | Google Workspace sign-in |
| API | FastAPI, sessions, permissions, business services | |
| AI | MCP tools, grounding check, offline mode | Claude agents (tested with simulated replies) |
| Data engineering | Ingestion, validation, transformation, DuckDB loading | BigQuery loading, Cloud Storage landing area |
| Google Cloud | | Cloud Run, BigQuery, Cloud Storage, IAM, Secret Manager, Scheduler |
| DevOps | GitHub Actions checks, Docker images | Terraform apply, deployment, rollback |

## Data flow

```mermaid
flowchart LR
  f[CSV and Excel<br/>three sales layouts] --> c{Matches a<br/>contract?}
  c -->|no| rf[File rejected<br/>and logged]
  c -->|yes| raw[(raw<br/>every row as received)]
  raw --> v{Row valid?}
  v -->|no| rr[(staging.rejected_records<br/>with reasons)]
  v -->|yes| stg[(staging<br/>typed, deduplicated)]
  stg --> fact[(analytics<br/>star schema)]
  fact --> q[Quality checks] --> views[Views] --> use[Portal, MCP tools, Looker Studio]
```

## One question to an agent

```mermaid
sequenceDiagram
  actor U as User
  participant A as API
  participant C as Claude
  participant M as MCP tools
  participant D as Repository
  U->>A: Which market declined last quarter?
  A->>A: Check session, role and rate limit
  A->>C: Question and the tools this role may use
  C-->>A: Call get_market_performance(...)
  A->>M: Call with a five-minute user token
  M->>D: Fixed query, permission check, market scope
  D-->>M: Rows, margin removed if not permitted
  M-->>A: Result (call is audited)
  A->>C: Result
  C-->>A: Answer
  A->>A: Match every figure to the results, ask once for a correction if any is missing
  A-->>U: Answer, evidence and check result
```

## Decisions

| Decision | Why | Cost |
|---|---|---|
| All SQL is BigQuery SQL; [core/engine.py](../core/engine.py) translates it for DuckDB | The project runs and is tested with no cloud account, using the same statements | Translation is not proof: run the live BigQuery test before relying on it |
| One repository class ([core/repository.py](../core/repository.py)) for dashboards and tools | Permissions, market scope and margin rules exist once | Every new question needs a method or a metric |
| The model picks from fixed tools, plus a metric query built from allowed names. It never writes SQL | Removes SQL injection and unbounded queries by design | Some questions cannot be answered; the assistant says so |
| A hand-written agent loop on the Claude Messages API, not a hosted agent service | Each tool call must run as the signed-in user, inside this platform, and be kept as evidence | We maintain about 100 lines of loop |
| Code calculates report tables; the model writes only commentary | Numbers cannot be misquoted in tables | Fixed layout |
| Offline mode when no Claude credential exists | The demo works for anyone | It is keyword matching, not AI, and is labelled so |
| Pipeline is a Python job rather than Dataflow or Composer | About 100,000 sales; a job costs nothing while idle | One process; revisit around tens of millions of rows per load |
| Folder `mcp_server/`, not `mcp/` | A folder called `mcp` would hide the `mcp` package it depends on | Differs from the original brief |
| Prices and amounts are FLOAT64 | Simple and precise enough for analytics | Not suitable for billing or ledgers |

## Repository

| Folder | Contents |
|---|---|
| `data_generator/` | Synthetic data with planted defects and business events |
| `pipelines/` | Ingestion, validation, transformation, loading |
| `sql/` | Tables, transforms, views, quality checks |
| `core/` | Settings, roles, engines, SQL guard, repository, audit |
| `mcp_server/` | Tool definitions and HTTP server |
| `agents/` | Three agents, loop, grounding check, report builder |
| `backend/` | FastAPI application |
| `frontend/` | React and TypeScript portal |
| `infrastructure/terraform/` | Cloud resources and access |
| `deployment/` | Dockerfiles and release scripts |
| `.github/workflows/` | Checks, deployment, rollback |
| `tests/` | Python unit, integration and live tests |
| `screenshots/` | Pictures for the README, made by the browser tests |

The SQL guard and MCP setup follow the approach of my earlier project, [ai-conversational-bi-platform](https://github.com/NeerajRawatDataAnalyst/ai-conversational-bi-platform).
