# The provider is mocked, so the tests need no AWS account
mock_provider "aws" {
  mock_resource "aws_ecr_repository" {
    defaults = {
      arn = "arn:aws:ecr:eu-west-3:123456789012:repository/tenon"
    }
  }
  mock_resource "aws_iam_openid_connect_provider" {
    defaults = {
      arn = "arn:aws:iam::123456789012:oidc-provider/gitlab.com"
    }
  }
}

run "published_images_cannot_change" {
  assert {
    condition     = aws_ecr_repository.app.image_tag_mutability == "IMMUTABLE"
    error_message = "A published tag could be overwritten."
  }
}

run "only_main_can_publish" {
  assert {
    condition = jsondecode(aws_iam_role.publisher.assume_role_policy).Statement[0].Condition == {
      StringEquals = {
        "gitlab.com:aud" = "https://gitlab.com"
        "gitlab.com:sub" = "project_path:ElrhAhmed/enterprise-devsecops-pipeline:ref_type:branch:ref:main"
      }
    }
    error_message = "Something other than the main branch of this project could publish."
  }
}

run "publisher_is_limited_to_one_repository" {
  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.publisher.policy).Statement :
      s.Resource == aws_ecr_repository.app.arn || s.Action == "ecr:GetAuthorizationToken"
    ])
    error_message = "The role reaches more than its own repository."
  }

  assert {
    condition     = !can(regex("Delete|ecr:\\*", aws_iam_role_policy.publisher.policy))
    error_message = "The role can delete images."
  }
}

run "only_main_can_plan" {
  assert {
    condition     = aws_iam_role.planner.assume_role_policy == aws_iam_role.publisher.assume_role_policy
    error_message = "Something other than the main branch of this project could read the infrastructure."
  }
}

run "planner_can_only_read" {
  assert {
    condition = alltrue([
      for action in flatten(jsondecode(aws_iam_role_policy.planner.policy).Statement[*].Action) :
      can(regex("^(ec2|ecr|eks|iam):(Describe|Get|List)", action))
    ])
    error_message = "The role that shows plans could change something."
  }
}

run "wildcard_project_is_refused" {
  command = plan

  variables {
    gitlab_project = "ElrhAhmed/*"
  }

  expect_failures = [var.gitlab_project]
}
