data "google_project" "this" {}

locals {
  labels   = { app = "sales-intelligence", environment = var.environment }
  datasets = toset(["raw", "staging", "analytics", "ops"])
  prefix   = "sip_"
  # Cloud Run's predictable address, so services can refer to each other without a dependency cycle.
  url        = { for s in ["api", "mcp", "web"] : s => "https://sip-${s}-${data.google_project.this.number}.${var.region}.run.app" }
  portal_url = var.portal_url != "" ? var.portal_url : local.url["web"]
  secrets    = concat(["sip-session-secret", "sip-mcp-token-secret", "sip-google-client-secret"], var.enable_claude ? ["sip-anthropic-api-key"] : [])
}

resource "google_project_service" "apis" {
  for_each = toset([
    "artifactregistry.googleapis.com", "bigquery.googleapis.com", "bigquerystorage.googleapis.com", "cloudscheduler.googleapis.com", "iam.googleapis.com",
    "iamcredentials.googleapis.com", "run.googleapis.com", "secretmanager.googleapis.com", "storage.googleapis.com", "sts.googleapis.com",
  ])
  service            = each.value
  disable_on_destroy = false
}

resource "google_artifact_registry_repository" "images" {
  repository_id = "sales-intelligence"
  location      = var.region
  format        = "DOCKER"
  labels        = local.labels
  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"
    most_recent_versions { keep_count = 20 }
  }
  cleanup_policies {
    id     = "delete-old"
    action = "DELETE"
    condition { older_than = "7776000s" }
  }
  depends_on = [google_project_service.apis]
}

# ---- data ------------------------------------------------------------------
resource "google_bigquery_dataset" "layer" {
  for_each                   = local.datasets
  dataset_id                 = "${local.prefix}${each.value}"
  location                   = var.data_location
  description                = "Sales intelligence, ${each.value} layer. Tables are created by the pipeline from sql/."
  labels                     = local.labels
  delete_contents_on_destroy = false
  depends_on                 = [google_project_service.apis]
}

resource "google_storage_bucket" "landing" {
  name                        = "${var.project_id}-sip-landing"
  location                    = var.data_location
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
  labels                      = local.labels
  versioning { enabled = true }
  lifecycle_rule {
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
    condition { age = 90 }
  }
  depends_on = [google_project_service.apis]
}

# ---- secrets: Terraform makes the containers, a person adds the values, so none reaches the state file ----
resource "google_secret_manager_secret" "secret" {
  for_each  = toset(local.secrets)
  secret_id = each.value
  labels    = local.labels
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}
