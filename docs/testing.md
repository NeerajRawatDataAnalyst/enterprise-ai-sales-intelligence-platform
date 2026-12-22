# Testing

## Results

Last full run: 22 December 2026, on a Windows development machine.

| Group | Result |
|---|---|
| **Passed locally** | 146 Python tests, 18 component tests, 5 browser tests, 3 Terraform tests, linting, type checks, security and dependency scans |
| **Passed against live services** | None |
| **Passed with mocks** (included above) | Claude API, Google sign-in, BigQuery and Cloud Storage requests, Terraform plan |
| **Passed on GitHub Actions** | The same checks, plus container builds, browser tests against the containers and image scans |
| **Not tested** | Answer quality from the live model, load and performance, deployment and rollback |
| **Needs cloud configuration** | 2 live tests (Claude, BigQuery), Cloud Run, Google sign-in, Looker Studio |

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

## Data load evidence

A clean local load on 22 December 2026, from newly generated files into an empty DuckDB database:

| Measure | Value |
|---|---|
| Status | Success |
| Files | 80 loaded, 0 refused |
| Rows received | 206,013 |
| Rows processed | 204,160, of which 98,950 are sales |
| Rows refused | 1,050 |
| Duplicates removed | 803 |
| Quality checks | 9 of 9 passed |
| Second run | 0 rows loaded, 80 files skipped |
| Duration | 66 seconds. An earlier run on the same machine took 31 |

Refused rows and corrections, by reason:

| Reason | Rows |
|---|---|
| Missing product code | 300 |
| Invalid number | 250 |
| Invalid currency | 200 |
| Invalid date | 100 |
| Unknown account | 100 |
| Unknown product | 100 |
| Duplicate sale / duplicate product | 800 / 3 |
| Missing account name, filled in and kept | 5 |

The generator plants these defects and records them in `data/synthetic/MANIFEST.json`. A test compares the pipeline's counts with that file, and another recalculates the headline KPIs directly from the sales table.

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

Set `SCREENSHOTS=../screenshots` to renew the pictures in the README. They are real captures at 1920 × 1080; the cover places one under a title.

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
