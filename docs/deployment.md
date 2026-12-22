# Deployment

**Status:** the Terraform passes `validate` and a plan test against a mocked provider, and CI builds the container images and runs browser tests against them. Nothing here has been applied to a real project, and the deploy and rollback workflows have not run. Treat your first deployment as a test.

You need a Google Cloud project with billing, a Google Workspace domain, an Anthropic API key, and `gcloud`, `terraform` and `docker`. Use a separate project per environment. Commands are for a Bash shell such as Cloud Shell.

## Status by component

| Component | Status |
|---|---|
| Local application | Verified: runs, all tests pass |
| Docker | Verified on GitHub Actions: images built and browser-tested. Not run on the development machine |
| BigQuery | Not verified. Requests are tested with a fake client; the same SQL runs on DuckDB |
| Cloud Run | Not verified. No service has been created |
| Google SSO | Not verified. Token checks are tested with a local signing key |
| Claude API | Not verified. The real SDK is tested with simulated replies |
| MCP | Verified locally over HTTP. Not verified as a private Cloud Run service |
| CI/CD | Checks verified. Deployment and rollback have not run |

## What Terraform creates

| Service | Resources |
|---|---|
| APIs | Every API the platform needs, switched on for you |
| BigQuery | Datasets `sip_raw`, `sip_staging`, `sip_analytics`, `sip_ops` |
| Cloud Storage | One private landing bucket with versioning |
| Cloud Run | Services `sip-web`, `sip-api`, `sip-mcp` (private), and the job `sip-pipeline` with a daily schedule |
| Secret Manager | Four empty secrets, filled in step 3 |
| Artifact Registry | One image repository |
| IAM | One service account for each service, plus one for GitHub |

Each service account has only the access it needs:

| Service | BigQuery | Other |
|---|---|---|
| API | Read analytics and staging; write `sip_ops` | Add files to the bucket, start the pipeline, call the MCP server |
| MCP server | Read analytics; write the audit log in `sip_ops` | |
| Pipeline | Write all four datasets | Read the bucket |
| GitHub | None | Push images, update Cloud Run. Uses short-lived tokens, no stored key |

## 1. Foundations

```bash
export PROJECT=your-project REGION=europe-west1
gcloud auth login && gcloud auth application-default login
gcloud config set project $PROJECT
gcloud storage buckets create gs://$PROJECT-tfstate --location=EU --uniform-bucket-level-access
gcloud storage buckets update gs://$PROJECT-tfstate --versioning
gcloud services enable cloudresourcemanager.googleapis.com serviceusage.googleapis.com

cd infrastructure/terraform
cp terraform.tfvars.example terraform.tfvars    # fill it in; keep deploy_services = false
terraform init -backend-config="bucket=$PROJECT-tfstate" -backend-config="prefix=sales-intelligence/staging"
terraform apply
```

This creates the datasets, landing bucket, identities, empty secrets and image repository.

## 2. Google sign-in

In the Google Cloud console, open **Google Auth Platform**, set the audience to **Internal**, and create a **Web application** client. Add the redirect address printed by `terraform output oauth_redirect_uri`. Put the client id in `terraform.tfvars`.

## 3. Secrets

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48), end='')" | gcloud secrets versions add sip-session-secret --data-file=-
python3 -c "import secrets; print(secrets.token_urlsafe(48), end='')" | gcloud secrets versions add sip-mcp-token-secret --data-file=-
read -rs V && printf %s "$V" | gcloud secrets versions add sip-google-client-secret --data-file=-   # paste the client secret, Enter
read -rs V && printf %s "$V" | gcloud secrets versions add sip-anthropic-api-key --data-file=-      # paste the key, Enter
unset V
```

## 4. Images and services

From the repository root:

```bash
REPO=$(terraform -chdir=infrastructure/terraform output -raw image_repository)
gcloud auth configure-docker $REGION-docker.pkg.dev
for app in backend frontend; do
  docker build --platform linux/amd64 -f deployment/docker/$app.Dockerfile -t $REPO/$app:first . && docker push $REPO/$app:first
done
terraform -chdir=infrastructure/terraform apply -var deploy_services=true -var backend_image=$REPO/backend:first -var frontend_image=$REPO/frontend:first
```

Then set `deploy_services = true` and both image values in `terraform.tfvars`, so later applies keep the services.

## 5. Load data

The pipeline creates the tables, so it must run before anyone signs in.

```bash
python -m data_generator.generate
gcloud storage cp -r data/synthetic/master data/synthetic/sales gs://$(terraform -chdir=infrastructure/terraform output -raw landing_bucket)/
gcloud run jobs execute sip-pipeline --region $REGION --wait
```

## 6. Check

```bash
bash deployment/scripts/verify.sh $(terraform -chdir=infrastructure/terraform output -raw portal_url)
```

Sign in with a bootstrap administrator address, then add users under **Administration**. Before trusting BigQuery results, run the [live tests](testing.md#live-tests).

## GitHub Actions

Set `github_repository` in `terraform.tfvars`, apply, then add these repository **variables** (none is secret):

| Variable | Value |
|---|---|
| `GCP_PROJECT`, `GCP_REGION` | Your project and region |
| `GCP_WORKLOAD_IDENTITY_PROVIDER` | `terraform output github_workload_identity_provider` |
| `GCP_DEPLOYER` | `terraform output github_deployer` |
| `PORTAL_URL` | `terraform output portal_url` |
| `DEPLOY_ENVIRONMENT` | `staging` or `production`; add required reviewers on that GitHub environment |

Until `GCP_PROJECT` is set, the deploy steps are skipped and only the checks run.

Each push to `main` runs all checks, builds both images, updates the pipeline job, then releases MCP server, API and portal in turn. Each release starts a new revision with no traffic, checks its health, moves traffic, checks again, and goes back by itself if that fails.

## Roll back

Run the **Roll back a service** workflow, or:

```bash
PROJECT=... REGION=... bash deployment/scripts/rollback.sh sip-api
```

This changes code only. Data can be recovered with BigQuery time travel (seven days by default) and versioned objects in the landing bucket.

## Adding another application

1. Add a Dockerfile in `deployment/docker/` and its name to the build loop in `deploy.yml`.
2. Copy a service block in `run.tf`, with its own identity in `iam.tf` and only the access it needs. Add it to `act_as` in `github.tf`.
3. Add a job in `deploy.yml` that calls `deploy-service.yml` with the service name, image and health path.

It then gets the same checks, gradual release and rollback.

## Operations

- **Pipeline:** runs daily at 05:00 UTC. The portal shows every run; job logs are in Cloud Logging. For alerts, add a Cloud Monitoring policy on failed Cloud Run job executions.
- **Cost:** services scale to zero. Queries are capped at 2 GB each. Set a budget alert, and a spend limit in the Claude Console.
- **Removal:** Cloud Run and BigQuery deletion protection must be turned off first, and data removed on purpose.
