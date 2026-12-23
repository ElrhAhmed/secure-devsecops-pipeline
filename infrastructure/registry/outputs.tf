output "repository_url" {
  description = "Where the pipeline pushes images"
  value       = aws_ecr_repository.app.repository_url
}

output "publisher_role_arn" {
  description = "Role that the publish job takes on"
  value       = aws_iam_role.publisher.arn
}

output "planner_role_arn" {
  description = "Role that the terraform_plan job takes on"
  value       = aws_iam_role.planner.arn
}
