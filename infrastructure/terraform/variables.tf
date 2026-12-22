variable "project_id" {
  type        = string
  description = "Google Cloud project id. Use one project per environment."
}

variable "region" {
  type        = string
  default     = "europe-west1"
  description = "Region for Cloud Run, Artifact Registry and Scheduler."
}

variable "data_location" {
  type        = string
  default     = "EU"
  description = "Location for BigQuery and Cloud Storage. It cannot be changed later without recreating the data."
}

variable "environment" {
  type    = string
  default = "staging"
  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "environment must be staging or production."
  }
}

variable "deploy_services" {
  type        = bool
  default     = false
  description = "Leave false for the first apply. Set true once the images are pushed and the secrets have values."
}

variable "backend_image" {
  type        = string
  default     = ""
  description = "Image used when the services are first created. Later releases come from GitHub Actions and are ignored here."
}

variable "frontend_image" {
  type    = string
  default = ""
}

variable "google_client_id" {
  type        = string
  default     = ""
  description = "OAuth web client id. It is public; its secret goes in Secret Manager."
}

variable "allowed_domains" {
  type        = string
  default     = ""
  description = "Comma-separated Google Workspace domains that may sign in."
}

variable "bootstrap_admin_emails" {
  type        = string
  default     = ""
  description = "Administrators registered on their first sign-in."
}

variable "portal_url" {
  type        = string
  default     = ""
  description = "Custom address of the portal, https://... Empty uses the Cloud Run address."
}

variable "enable_claude" {
  type        = bool
  default     = true
  description = "False runs the assistants in offline mode, with no Anthropic key."
}

variable "pipeline_schedule" {
  type        = string
  default     = "0 5 * * *"
  description = "Cron schedule (UTC) of the pipeline."
}

variable "github_repository" {
  type        = string
  default     = ""
  description = "owner/name of the repository allowed to deploy. Empty creates no GitHub access."
}
