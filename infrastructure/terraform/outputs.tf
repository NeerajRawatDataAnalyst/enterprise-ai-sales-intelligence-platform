output "portal_url" { value = local.portal_url }
output "oauth_redirect_uri" {
  value       = "${local.portal_url}/api/auth/callback"
  description = "Add this to the OAuth client."
}
output "image_repository" { value = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}" }
output "landing_bucket" { value = google_storage_bucket.landing.name }
output "secrets_to_fill" { value = local.secrets }
output "github_workload_identity_provider" { value = one(google_iam_workload_identity_pool_provider.github[*].name) }
output "github_deployer" { value = one(google_service_account.deployer[*].email) }
