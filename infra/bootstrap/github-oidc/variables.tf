variable "aws_region" {
  description = "AWS region for regional resources and permissions scoping"
  type        = string
  default     = "us-east-2"
}

variable "github_org" {
  description = "GitHub user or organization name owning the repository"
  type        = string
}

variable "github_repo" {
  description = "GitHub repository name"
  type        = string
  default     = "cloud-ledger-pipeline"
}

variable "github_environment" {
  description = "Optional GitHub Actions environment name to require in the trust policy (leave empty to match branch ref instead)"
  type        = string
  default     = "dev"
}

variable "github_branch" {
  description = "GitHub branch used when github_environment is empty"
  type        = string
  default     = "dev"
}

variable "tfstate_bucket_name" {
  description = "S3 bucket name storing Terraform state and native lockfiles"
  type        = string
  default     = "s3-tfstate-bucket-cloud-ledger-pipeline-in-ohio"
}

variable "state_key_prefix" {
  description = "State key prefix allowed for this deployment role (e.g., dev/ or prod/)"
  type        = string
  default     = "dev/"
}

variable "role_name" {
  description = "IAM role name assumed by GitHub Actions"
  type        = string
  default     = "github-actions-ledger-dev"
}

variable "create_oidc_provider" {
  description = "Set to false if a GitHub OIDC provider already exists in this AWS account"
  type        = bool
  default     = true
}