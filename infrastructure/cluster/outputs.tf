output "deployer_role_arn" {
  description = "Role that the deploy job takes on"
  value       = aws_iam_role.deployer.arn
}

output "connect_command" {
  description = "Lets kubectl on your computer reach the cluster"
  value       = "aws eks update-kubeconfig --region ${var.region} --name ${aws_eks_cluster.main.name}"
}
