resource "aws_iam_role" "cluster" {
  name = "${var.name}-cluster"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "eks.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "cluster" {
  role       = aws_iam_role.cluster.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"
}

resource "aws_eks_cluster" "main" {
  # checkov:skip=CKV_AWS_38:GitLab runners have no fixed address. Every request still needs an AWS identity
  # checkov:skip=CKV_AWS_39:GitLab runners reach the cluster over the internet
  # checkov:skip=CKV_AWS_58:EKS already encrypts secrets. A customer-managed key costs money each month
  # checkov:skip=CKV_AWS_37:Only the logs that show who did what are kept, to limit the cost
  # checkov:skip=CKV_AWS_339:AWS supports 1.37, but the list inside Checkov is older
  name     = var.name
  version  = var.kubernetes_version
  role_arn = aws_iam_role.cluster.arn

  enabled_cluster_log_types = ["audit", "authenticator"]

  vpc_config {
    subnet_ids              = [for subnet in aws_subnet.public : subnet.id]
    endpoint_public_access  = true
    endpoint_private_access = true
  }

  # Whoever runs Terraform becomes administrator
  access_config {
    authentication_mode                         = "API"
    bootstrap_cluster_creator_admin_permissions = true
  }

  # Extended support for old versions costs six times more
  upgrade_policy {
    support_type = "STANDARD"
  }

  # EKS needs this policy until the cluster is gone, to remove its network interfaces
  depends_on = [aws_iam_role_policy_attachment.cluster]
}
