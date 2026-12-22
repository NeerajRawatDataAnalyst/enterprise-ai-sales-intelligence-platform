locals {
  on = var.deploy_services ? 1 : 0
  warehouse_env = {
    ENVIRONMENT       = var.environment
    WAREHOUSE         = "bigquery"
    GCP_PROJECT       = var.project_id
    BQ_LOCATION       = var.data_location
    BQ_DATASET_PREFIX = local.prefix
  }
  api_env = merge(local.warehouse_env, {
    AUTH_MODE              = "google"
    GOOGLE_CLIENT_ID       = var.google_client_id
    ALLOWED_DOMAINS        = var.allowed_domains
    BOOTSTRAP_ADMIN_EMAILS = var.bootstrap_admin_emails
    APP_BASE_URL           = local.portal_url
    LANDING_BUCKET         = google_storage_bucket.landing.name
    PIPELINE_JOB           = "projects/${var.project_id}/locations/${var.region}/jobs/sip-pipeline"
    MCP_URL                = "${local.url["mcp"]}/mcp"
    MCP_USE_IAM            = "true"
    AI_MODE                = var.enable_claude ? "claude" : "offline"
  })
  api_secrets = merge(
    { SESSION_SECRET = "sip-session-secret", MCP_TOKEN_SECRET = "sip-mcp-token-secret", GOOGLE_CLIENT_SECRET = "sip-google-client-secret" },
    var.enable_claude ? { ANTHROPIC_API_KEY = "sip-anthropic-api-key" } : {}
  )
}

resource "google_cloud_run_v2_service" "api" {
  count    = local.on
  name     = "sip-api"
  location = var.region
  labels   = local.labels
  template {
    service_account                  = google_service_account.svc["api"].email
    timeout                          = "300s"
    max_instance_request_concurrency = 40
    scaling {
      min_instance_count = 0
      max_instance_count = 5
    }
    containers {
      image = var.backend_image
      resources { limits = { cpu = "1", memory = "1Gi" } }
      startup_probe {
        http_get { path = "/api/health" }
        period_seconds    = 5
        failure_threshold = 24
      }
      dynamic "env" {
        for_each = local.api_env
        content {
          name  = env.key
          value = env.value
        }
      }
      dynamic "env" {
        for_each = local.api_secrets
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.secret[env.value].secret_id
              version = "latest"
            }
          }
        }
      }
    }
  }
  lifecycle {
    ignore_changes = [client, client_version, template[0].containers[0].image, template[0].revision, traffic]
    precondition {
      condition     = var.backend_image != "" && var.google_client_id != "" && var.allowed_domains != "" && var.bootstrap_admin_emails != ""
      error_message = "Set backend_image, google_client_id, allowed_domains and bootstrap_admin_emails before deploy_services = true."
    }
  }
  depends_on = [google_secret_manager_secret_iam_member.access]
}

resource "google_cloud_run_v2_service" "mcp" {
  count    = local.on
  name     = "sip-mcp"
  location = var.region
  labels   = local.labels
  template {
    service_account = google_service_account.svc["mcp"].email
    timeout         = "60s"
    scaling {
      min_instance_count = 0
      max_instance_count = 5
    }
    containers {
      image   = var.backend_image
      command = ["python", "-m", "mcp_server.server"]
      resources { limits = { cpu = "1", memory = "512Mi" } }
      startup_probe {
        http_get { path = "/health" }
        period_seconds    = 5
        failure_threshold = 24
      }
      dynamic "env" {
        for_each = merge(local.warehouse_env, { MCP_PUBLIC_URL = local.url["mcp"] })
        content {
          name  = env.key
          value = env.value
        }
      }
      env {
        name = "MCP_TOKEN_SECRET"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.secret["sip-mcp-token-secret"].secret_id
            version = "latest"
          }
        }
      }
    }
  }
  lifecycle { ignore_changes = [client, client_version, template[0].containers[0].image, template[0].revision, traffic] }
  depends_on = [google_secret_manager_secret_iam_member.access]
}

resource "google_cloud_run_v2_service" "web" {
  count    = local.on
  name     = "sip-web"
  location = var.region
  labels   = local.labels
  template {
    service_account = google_service_account.svc["web"].email
    timeout         = "300s"
    scaling {
      min_instance_count = 0
      max_instance_count = 3
    }
    containers {
      image = var.frontend_image
      resources { limits = { cpu = "1", memory = "512Mi" } }
      startup_probe {
        http_get { path = "/healthz" }
      }
      env {
        name  = "API_UPSTREAM"
        value = local.url["api"]
      }
      env {
        name  = "API_HOST"
        value = trimprefix(local.url["api"], "https://")
      }
    }
  }
  lifecycle {
    ignore_changes = [client, client_version, template[0].containers[0].image, template[0].revision, traffic]
    precondition {
      condition     = var.frontend_image != ""
      error_message = "Set frontend_image before deploy_services = true."
    }
  }
  depends_on = [google_cloud_run_v2_service.api]
}

resource "google_cloud_run_v2_job" "pipeline" {
  count    = local.on
  name     = "sip-pipeline"
  location = var.region
  labels   = local.labels
  template {
    parallelism = 1
    task_count  = 1
    template {
      service_account = google_service_account.svc["pipeline"].email
      timeout         = "3600s"
      max_retries     = 1 # safe: files are identified by content hash and merges are idempotent
      containers {
        image   = var.backend_image
        command = ["python", "-m", "pipelines.runner", "--trigger", "cloud-run-job"]
        resources { limits = { cpu = "2", memory = "4Gi" } }
        dynamic "env" {
          for_each = merge(local.warehouse_env, { LANDING_BUCKET = google_storage_bucket.landing.name })
          content {
            name  = env.key
            value = env.value
          }
        }
      }
    }
  }
  lifecycle { ignore_changes = [client, client_version, template[0].template[0].containers[0].image] }
}

# The portal and API are reachable by anyone; the API authenticates every data request itself. The MCP server is private.
resource "google_cloud_run_v2_service_iam_member" "public" {
  for_each = var.deploy_services ? { api = google_cloud_run_v2_service.api[0].name, web = google_cloud_run_v2_service.web[0].name } : {}
  name     = each.value
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}

resource "google_cloud_run_v2_service_iam_member" "mcp_from_api" {
  count    = local.on
  name     = google_cloud_run_v2_service.mcp[0].name
  location = var.region
  role     = "roles/run.invoker"
  member   = local.sa["api"]
}

resource "google_cloud_run_v2_job_iam_member" "run_pipeline" {
  for_each = var.deploy_services ? toset(["api", "scheduler"]) : []
  name     = google_cloud_run_v2_job.pipeline[0].name
  location = var.region
  role     = "roles/run.invoker"
  member   = local.sa[each.value]
}

resource "google_cloud_scheduler_job" "pipeline" {
  count     = local.on
  name      = "sip-pipeline"
  region    = var.region
  schedule  = var.pipeline_schedule
  time_zone = "Etc/UTC"
  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/${google_cloud_run_v2_job.pipeline[0].id}:run"
    oauth_token { service_account_email = google_service_account.svc["scheduler"].email }
  }
}
