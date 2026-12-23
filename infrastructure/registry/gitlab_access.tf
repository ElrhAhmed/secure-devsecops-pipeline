resource "aws_iam_openid_connect_provider" "gitlab" {
  url            = "https://gitlab.com"
  client_id_list = ["https://gitlab.com"]
}

resource "aws_iam_role" "publisher" {
  name                 = "${var.repository_name}-image-publisher"
  description          = "Lets the main branch pipeline publish images"
  max_session_duration = 3600

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = aws_iam_openid_connect_provider.gitlab.arn }
      Condition = {
        StringEquals = {
          "gitlab.com:aud" = "https://gitlab.com"
          "gitlab.com:sub" = "project_path:${var.gitlab_project}:ref_type:branch:ref:main"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "publisher" {
  name = "publish-images"
  role = aws_iam_role.publisher.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # AWS can't limit this action to one repository
        Sid      = "SignIn"
        Effect   = "Allow"
        Action   = "ecr:GetAuthorizationToken"
        Resource = "*"
      },
      {
        Sid    = "Publish"
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:BatchGetImage",
          "ecr:CompleteLayerUpload",
          "ecr:DescribeImages",
          "ecr:InitiateLayerUpload",
          "ecr:PutImage",
          "ecr:UploadLayerPart",
        ]
        Resource = aws_ecr_repository.app.arn
      },
    ]
  })
}

resource "aws_iam_role" "planner" {
  name                 = "${var.repository_name}-terraform-planner"
  description          = "Lets the main branch pipeline show Terraform plans"
  max_session_duration = 3600

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = aws_iam_openid_connect_provider.gitlab.arn }
      Condition = {
        StringEquals = {
          "gitlab.com:aud" = "https://gitlab.com"
          "gitlab.com:sub" = "project_path:${var.gitlab_project}:ref_type:branch:ref:main"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "planner" {
  name = "read-infrastructure"
  role = aws_iam_role.planner.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # AWS can't limit these actions to single resources
        Sid    = "FindResources"
        Effect = "Allow"
        Action = [
          "ec2:DescribeInternetGateways",
          "ec2:DescribeLaunchTemplateVersions",
          "ec2:DescribeLaunchTemplates",
          "ec2:DescribeNetworkAcls",
          "ec2:DescribeRouteTables",
          "ec2:DescribeSecurityGroups",
          "ec2:DescribeSubnets",
          "ec2:DescribeVpcs",
          "iam:ListOpenIDConnectProviders",
        ]
        Resource = "*"
      },
      {
        Sid    = "ReadProject"
        Effect = "Allow"
        Action = [
          "ec2:DescribeVpcAttribute",
          "ecr:DescribeRepositories",
          "ecr:GetLifecyclePolicy",
          "ecr:ListTagsForResource",
          "eks:DescribeAccessEntry",
          "eks:DescribeCluster",
          "eks:DescribeNodegroup",
          "eks:ListAssociatedAccessPolicies",
          "iam:GetOpenIDConnectProvider",
          "iam:GetRole",
          "iam:GetRolePolicy",
          "iam:ListAttachedRolePolicies",
          "iam:ListRolePolicies",
        ]
        Resource = [
          aws_ecr_repository.app.arn,
          aws_iam_openid_connect_provider.gitlab.arn,
          "arn:aws:ec2:${var.region}:*:vpc/*",
          "arn:aws:eks:${var.region}:*:*/${var.cluster_name}",
          "arn:aws:eks:${var.region}:*:*/${var.cluster_name}/*",
          "arn:aws:iam::*:role/${var.cluster_name}-*",
          "arn:aws:iam::*:role/${var.repository_name}-*",
        ]
      },
    ]
  })
}
