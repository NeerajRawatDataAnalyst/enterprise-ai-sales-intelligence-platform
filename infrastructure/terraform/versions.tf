terraform {
  required_version = ">= 1.9"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.0"
    }
  }
  # terraform init -backend-config="bucket=YOUR_STATE_BUCKET" -backend-config="prefix=sales-intelligence/ENVIRONMENT"
  backend "gcs" {}
}

provider "google" {
  project = var.project_id
  region  = var.region
}
