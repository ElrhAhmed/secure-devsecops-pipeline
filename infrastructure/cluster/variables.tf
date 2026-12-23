variable "region" {
  description = "AWS region of the cluster"
  type        = string
  default     = "eu-west-3" # Paris
}

variable "name" {
  description = "Name of the cluster, and of the namespace the pipeline deploys to"
  type        = string
  default     = "tenon"
}

variable "kubernetes_version" {
  description = "Kubernetes version of the cluster"
  type        = string
  default     = "1.37"
}

variable "node_type" {
  description = "Instance type of the nodes. The AWS free plan allows only a few small ones"
  type        = string
  default     = "t3.small"
}

variable "node_count" {
  description = "Number of nodes"
  type        = number
  default     = 2
}

variable "gitlab_project" {
  description = "Full path of the GitLab project that may deploy"
  type        = string
  default     = "ElrhAhmed/enterprise-devsecops-pipeline"

  # A wildcard would let other projects deploy
  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)+$", var.gitlab_project))
    error_message = "Use the full path, such as group/project, without wildcards."
  }
}
