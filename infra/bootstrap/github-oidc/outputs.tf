output "oidc_provider_arn" {
  description = "ARN of the GitHub Actions OIDC provider"
  value       = local.oidc_provider_arn
}

output "deployer_role_arn" {
  description = "ARN to put in GitHub Actions AWS_OIDC_ROLE_ARN_DEV"
  value       = aws_iam_role.deployer.arn
}

output "allowed_sub_patterns" {
  description = "Allowed GitHub OIDC subject patterns for the deployer role"
  value       = local.allowed_sub_patterns
}