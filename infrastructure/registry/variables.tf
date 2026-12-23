variable "region" {
  description = "AWS region of the registry"
  type        = string
  default     = "eu-west-3" # Paris
}

variable "repository_name" {
  description = "Name of the image repository"
  type        = string
  default     = "tenon"
}

variable "cluster_name" {
  description = "Name of the cluster that the pipeline may read"
  type        = string
  default     = "tenon"
}

variable "gitlab_project" {
  description = "Full path of the GitLab project that may publish images"
  type        = string
  default     = "ElrhAhmed/enterprise-devsecops-pipeline"

  # A wildcard would let other projects publish
  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)+$", var.gitlab_project))
    error_message = "Use the full path, such as group/project, without wildcards."
  }
}

variable "kept_images" {
  description = "How many published images to keep"
  type        = number
  default     = 10

  validation {
    condition     = var.kept_images >= 2
    error_message = "Keep at least two images, so that a rollback is possible."
  }
}
