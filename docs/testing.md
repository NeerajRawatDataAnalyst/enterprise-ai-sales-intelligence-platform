# Testing

## What has and has not been run

| Area | How it was tested | Real service used? |
|---|---|---|
| Generator, pipeline, SQL, dashboards' figures | Run on DuckDB, results compared with the planted defects and events | DuckDB: yes. BigQuery: **no** |
| Roles, scope, sessions, uploads, reports | API tests and browser tests on a local stack | Yes, locally |
| MCP server | In process, and over real HTTP on localhost | Yes, locally |
| Google sign-in | Our code checked with a locally made signing key | **Mocked** |
| Claude agents | The real Anthropic SDK over a mocked connection: loop, permissions, corrections, errors | **Mocked.** Answer quality is untested |
| Offline assistant | Every example question run on real warehouse data | Yes, but it is not AI |
| BigQuery and Cloud Storage adapters | Requests checked with fake clients | **Mocked** |
| Terraform | `fmt`, `validate`, plan against a mocked provider | **Mocked** |
| Workflows and scripts | Checks run on GitHub Actions; `verify.sh` run against the local portal | Checks: yes. Deploy and rollback: **not run** |
| Container images | Built, started together and browser-tested on GitHub Actions | Yes, on a CI machine. Not on Cloud Run |

## Run the tests

```powershell
pip install -r requirements-dev.txt
```

```powershell
pytest
```

```powershell
npm --prefix frontend test
```

Browser tests need the local API and portal running (see the [README](../README.md#run-it-locally)). They load a small rejected file and create a report.

```powershell
cd frontend; npx playwright install chromium; npm run e2e
```

Set `SCREENSHOTS=../docs/screenshots` to renew the pictures in the README.

Terraform:

```powershell
cd infrastructure/terraform; terraform init -backend=false; terraform validate; terraform test
```

## Live tests

These use real services and cost a small amount. They are skipped unless you ask for them.

| Test | Needs |
|---|---|
| `RUN_LIVE_CLAUDE=1 pytest tests/live -k claude` | `ant auth login`, or `ANTHROPIC_API_KEY` |
| `RUN_LIVE_BIGQUERY=1 GCP_PROJECT=... pytest tests/live -k bigquery` | `gcloud auth application-default login`. Creates temporary `sip_livetest_*` datasets and deletes them |
