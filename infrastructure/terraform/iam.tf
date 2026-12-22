# One identity per service, each with only what it needs.
resource "google_service_account" "svc" {
  for_each = {
    api       = "Portal API"
    mcp       = "MCP tool server"
    web       = "Portal web server (no cloud access)"
    pipeline  = "Data pipeline"
    scheduler = "Starts the pipeline"
  }
  account_id   = "sip-${each.key}"
  display_name = each.value
  depends_on   = [google_project_service.apis]
}

locals {
  sa = { for k, v in google_service_account.svc : k => "serviceAccount:${v.email}" }

  dataset_access = {
    api-analytics      = { who = "api", dataset = "analytics", role = "roles/bigquery.dataViewer" }
    api-staging        = { who = "api", dataset = "staging", role = "roles/bigquery.dataViewer" } # rejected rows on the monitoring page
    api-ops            = { who = "api", dataset = "ops", role = "roles/bigquery.dataEditor" }     # users, audit, reports
    mcp-analytics      = { who = "mcp", dataset = "analytics", role = "roles/bigquery.dataViewer" }
    mcp-ops            = { who = "mcp", dataset = "ops", role = "roles/bigquery.dataEditor" } # audit
    pipeline-raw       = { who = "pipeline", dataset = "raw", role = "roles/bigquery.dataEditor" }
    pipeline-staging   = { who = "pipeline", dataset = "staging", role = "roles/bigquery.dataEditor" }
    pipeline-analytics = { who = "pipeline", dataset = "analytics", role = "roles/bigquery.dataEditor" }
    pipeline-ops       = { who = "pipeline", dataset = "ops", role = "roles/bigquery.dataEditor" }
  }

  secret_access = merge(
    { api-session = { who = "api", secret = "sip-session-secret" }, api-mcp = { who = "api", secret = "sip-mcp-token-secret" },
    api-google = { who = "api", secret = "sip-google-client-secret" }, mcp-token = { who = "mcp", secret = "sip-mcp-token-secret" } },
    var.enable_claude ? { api-claude = { who = "api", secret = "sip-anthropic-api-key" } } : {}
  )
}

resource "google_project_iam_member" "bigquery_jobs" {
  for_each = toset(["api", "mcp", "pipeline"])
  project  = var.project_id
  role     = "roles/bigquery.jobUser"
  member   = local.sa[each.value]
}

resource "google_bigquery_dataset_iam_member" "access" {
  for_each   = local.dataset_access
  dataset_id = google_bigquery_dataset.layer[each.value.dataset].dataset_id
  role       = each.value.role
  member     = local.sa[each.value.who]
}

resource "google_storage_bucket_iam_member" "upload" {
  bucket = google_storage_bucket.landing.name
  role   = "roles/storage.objectCreator" # may add files, not read or replace them
  member = local.sa["api"]
}

resource "google_storage_bucket_iam_member" "read" {
  bucket = google_storage_bucket.landing.name
  role   = "roles/storage.objectViewer"
  member = local.sa["pipeline"]
}

resource "google_secret_manager_secret_iam_member" "access" {
  for_each  = local.secret_access
  secret_id = google_secret_manager_secret.secret[each.value.secret].id
  role      = "roles/secretmanager.secretAccessor"
  member    = local.sa[each.value.who]
}
