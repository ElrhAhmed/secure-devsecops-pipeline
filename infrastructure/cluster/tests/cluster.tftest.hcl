# The mock stands in for AWS, so these tests need no account and create nothing
mock_provider "aws" {
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_eks_cluster" {
    defaults = { arn = "arn:aws:eks:eu-west-3:123456789012:cluster/tenon" }
  }
  mock_resource "aws_launch_template" {
    defaults = { id = "lt-0123456789abcdef0", latest_version = 1 }
  }
  mock_data "aws_iam_openid_connect_provider" {
    defaults = { arn = "arn:aws:iam::123456789012:oidc-provider/gitlab.com" }
  }
}

run "only_main_can_deploy" {
  assert {
    condition = jsondecode(aws_iam_role.deployer.assume_role_policy).Statement[0].Condition == {
      StringEquals = {
        "gitlab.com:aud" = "https://gitlab.com"
        "gitlab.com:sub" = "project_path:ElrhAhmed/enterprise-devsecops-pipeline:ref_type:branch:ref:main"
      }
    }
    error_message = "Something other than the main branch of this project could deploy."
  }
}

run "deployer_is_limited_to_its_namespace" {
  assert {
    condition = (
      aws_eks_access_policy_association.deployer.access_scope[0].type == "namespace" &&
      aws_eks_access_policy_association.deployer.access_scope[0].namespaces == toset(["tenon"])
    )
    error_message = "The pipeline could change the whole cluster."
  }

  assert {
    condition     = jsondecode(aws_iam_role_policy.deployer.policy).Statement[0].Action == "eks:DescribeCluster"
    error_message = "The role can do more on AWS than find the cluster."
  }
}

run "containers_cannot_reach_server_credentials" {
  assert {
    condition = (
      aws_launch_template.node.metadata_options[0].http_tokens == "required" &&
      aws_launch_template.node.metadata_options[0].http_put_response_hop_limit == 1
    )
    error_message = "A container could take over the rights of its server."
  }
}
