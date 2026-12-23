terraform {
  required_version = "~> 1.17.3"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }

  # GitLab stores and locks the state. It never goes into Git.
  # Sign in with TF_HTTP_USERNAME and TF_HTTP_PASSWORD (a GitLab access token)
  backend "http" {
    address        = "https://gitlab.com/api/v4/projects/88680893/terraform/state/cluster"
    lock_address   = "https://gitlab.com/api/v4/projects/88680893/terraform/state/cluster/lock"
    unlock_address = "https://gitlab.com/api/v4/projects/88680893/terraform/state/cluster/lock"
    lock_method    = "POST"
    unlock_method  = "DELETE"
    retry_wait_min = 5
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project   = "enterprise-devsecops-pipeline"
      ManagedBy = "terraform"
    }
  }
}
