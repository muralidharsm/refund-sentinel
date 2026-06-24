# Optional: Agent Runtime deployment skeleton.
# Deployment is NOT required for judging. This is a minimal, redacted skeleton
# showing where the managed Agent Runtime resource would be declared. Real
# project/region values go in a git-ignored terraform.tfvars (never commit it).

terraform {
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
  }
}

variable "project_id" { type = string }
variable "region" {
  type    = string
  default = "us-central1"
}

provider "google" {
  project = var.project_id
  region  = var.region
}

# Placeholder — populated by `agents-cli deploy` against Agent Runtime.
# resource "google_agent_runtime_agent" "refund_sentinel" {
#   name        = "refund-sentinel"
#   source_dir  = "../../refund_sentinel"
#   entrypoint  = "refund_sentinel.agent:root_agent"
# }
