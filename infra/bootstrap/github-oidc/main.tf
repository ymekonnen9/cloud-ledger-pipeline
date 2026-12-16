data "aws_caller_identity" "current" {}

resource "aws_iam_openid_connect_provider" "github" {
  count = var.create_oidc_provider ? 1 : 0

  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]

  tags = {
    Name      = "github-actions-oidc"
    Project   = "cloud-ledger-pipeline"
    ManagedBy = "terraform"
  }
}

locals {
  oidc_provider_arn = var.create_oidc_provider ? aws_iam_openid_connect_provider.github[0].arn : "arn:aws:iam::${data.aws_caller_identity.current.account_id}:oidc-provider/token.actions.githubusercontent.com"

  allowed_sub_patterns = trim(var.github_environment, " ") != "" ? [
    "repo:${var.github_org}@*/${var.github_repo}@*:environment:${var.github_environment}",
    "repo:${var.github_org}/${var.github_repo}:environment:${var.github_environment}",
    ] : [
    "repo:${var.github_org}@*/${var.github_repo}@*:ref:refs/heads/${var.github_branch}",
    "repo:${var.github_org}/${var.github_repo}:ref:refs/heads/${var.github_branch}",
  ]
  clean_state_prefix = trim(var.state_key_prefix, "/")
}

data "aws_iam_policy_document" "github_oidc_trust" {
  statement {
    sid     = "AllowGitHubActionsOidcAssumeRole"
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [local.oidc_provider_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values   = local.allowed_sub_patterns
    }
  }
}

resource "aws_iam_role" "deployer" {
  name                 = var.role_name
  description          = "Assumed via GitHub OIDC to deploy cloud-ledger-pipeline infrastructure"
  assume_role_policy   = data.aws_iam_policy_document.github_oidc_trust.json
  max_session_duration = 3600

  tags = {
    Name      = var.role_name
    Project   = "cloud-ledger-pipeline"
    ManagedBy = "terraform"
  }
}

data "aws_iam_policy_document" "deployer_permissions" {
  # Terraform S3 backend state & native lockfile access scoped to this environment prefix
  statement {
    sid    = "TerraformStateBucketAccess"
    effect = "Allow"
    actions = [
      "s3:ListBucket",
      "s3:GetBucketLocation",
    ]
    resources = ["arn:aws:s3:::${var.tfstate_bucket_name}"]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["", "${local.clean_state_prefix}/*"]
    }
  }

  statement {
    sid    = "TerraformStateObjectsAndLocks"
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
      "s3:DeleteObject",
    ]
    resources = ["arn:aws:s3:::${var.tfstate_bucket_name}/${local.clean_state_prefix}/*"]
  }

  # Application intake S3 bucket management
  statement {
    sid    = "ManageRawIntakeBucket"
    effect = "Allow"
    actions = [
      "s3:*",
    ]
    resources = [
      "arn:aws:s3:::*ledger*intake*",
      "arn:aws:s3:::*ledger*intake*/*",
      "arn:aws:s3:::*dev-ledger*",
      "arn:aws:s3:::*dev-ledger*/*",
    ]
  }

  # Core compute, database, networking, messaging, ingress, logs, and module IAM roles
  statement {
    sid    = "ManageLedgerInfrastructure"
    effect = "Allow"
    actions = [
      "ec2:*",
      "rds:*",
      "sqs:*",
      "apigateway:*",
      "lambda:*",
      "events:*",
      "logs:*",
      "iam:*",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "deployer" {
  name   = "${var.role_name}-policy"
  role   = aws_iam_role.deployer.id
  policy = data.aws_iam_policy_document.deployer_permissions.json
}