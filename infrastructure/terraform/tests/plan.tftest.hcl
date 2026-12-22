# Plans against a mocked provider: no Google account is used and nothing is created.
mock_provider "google" {
  mock_data "google_project" {
    defaults = { number = "123456789" }
  }
}

variables {
  project_id        = "demo-project"
  github_repository = "owner/repo"
}

run "first_apply_creates_no_services" {
  command = plan
  assert {
    condition     = length(google_cloud_run_v2_service.api) == 0 && length(google_bigquery_dataset.layer) == 4
    error_message = "The first apply should create the foundations only."
  }
  assert {
    condition     = google_storage_bucket.landing.public_access_prevention == "enforced"
    error_message = "The landing bucket must never be public."
  }
}

run "services" {
  command = plan
  variables {
    deploy_services        = true
    backend_image          = "example/backend:1"
    frontend_image         = "example/web:1"
    google_client_id       = "client"
    allowed_domains        = "example.com"
    bootstrap_admin_emails = "admin@example.com"
  }
  assert {
    condition     = !contains(keys(google_cloud_run_v2_service_iam_member.public), "mcp")
    error_message = "The MCP server must not be public."
  }
  assert {
    condition     = local.api_env.AUTH_MODE == "google" && local.api_env.MCP_USE_IAM == "true"
    error_message = "Deployed services must use Google sign-in and IAM between services."
  }
  assert {
    condition     = alltrue([for k, v in local.dataset_access : v.role == "roles/bigquery.dataViewer" if v.dataset == "analytics" && v.who != "pipeline"])
    error_message = "Only the pipeline may write to the analytics dataset."
  }
}

run "services_need_configuration" {
  command = plan
  variables { deploy_services = true }
  expect_failures = [google_cloud_run_v2_service.api]
}
