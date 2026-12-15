locals {
  raw_key_pattern = trim(var.s3_archive_prefix, "/") != "" ? "${trim(var.s3_archive_prefix, "/")}/raw/*" : "raw/*"
}

data "aws_iam_policy_document" "lambda_assume_role" {
  statement {
    sid     = "AllowLambdaAssumeRole"
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

# --- Worker Lambda IAM Role & Scoped Policies ---

data "aws_iam_policy_document" "worker_vpc_logs" {
  statement {
    sid    = "CreateWriteWorkerLogs"
    effect = "Allow"
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = ["${aws_cloudwatch_log_group.worker.arn}:*"]
  }

  statement {
    sid    = "ManageVpcNetworkInterfaces"
    effect = "Allow"
    actions = [
      "ec2:CreateNetworkInterface",
      "ec2:DescribeNetworkInterfaces",
      "ec2:DeleteNetworkInterface",
      "ec2:AssignPrivateIpAddresses",
      "ec2:UnassignPrivateIpAddresses",
    ]
    resources = ["*"]
  }
}

data "aws_iam_policy_document" "worker_sqs_and_s3" {
  statement {
    sid    = "ConsumeTransfersQueue"
    effect = "Allow"
    actions = [
      "sqs:ReceiveMessage",
      "sqs:DeleteMessage",
      "sqs:GetQueueAttributes",
    ]
    resources = [var.transfers_queue_arn]
  }

  statement {
    sid       = "ArchiveRawPayloadObjects"
    effect    = "Allow"
    actions   = ["s3:PutObject"]
    resources = ["${var.raw_intake_bucket_arn}/${local.raw_key_pattern}"]
  }
}

resource "aws_iam_role" "worker" {
  name_prefix        = "${var.name_prefix}-worker-role-"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume_role.json

  tags = {
    Name = "${var.name_prefix}-worker-role"
  }
}

resource "aws_iam_role_policy" "worker_vpc_logs" {
  name   = "${var.name_prefix}-worker-vpc-logs"
  role   = aws_iam_role.worker.id
  policy = data.aws_iam_policy_document.worker_vpc_logs.json
}

resource "aws_iam_role_policy" "worker_sqs_and_s3" {
  name   = "${var.name_prefix}-worker-sqs-s3"
  role   = aws_iam_role.worker.id
  policy = data.aws_iam_policy_document.worker_sqs_and_s3.json
}

# --- Reconciliation Lambda IAM Role & Scoped Policies ---

data "aws_iam_policy_document" "reconciliation_vpc_logs" {
  statement {
    sid    = "CreateWriteReconciliationLogs"
    effect = "Allow"
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = ["${aws_cloudwatch_log_group.reconciliation.arn}:*"]
  }

  statement {
    sid    = "ManageVpcNetworkInterfaces"
    effect = "Allow"
    actions = [
      "ec2:CreateNetworkInterface",
      "ec2:DescribeNetworkInterfaces",
      "ec2:DeleteNetworkInterface",
      "ec2:AssignPrivateIpAddresses",
      "ec2:UnassignPrivateIpAddresses",
    ]
    resources = ["*"]
  }
}

data "aws_iam_policy_document" "reconciliation_s3_read" {
  statement {
    sid       = "ListRawIntakeBucket"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [var.raw_intake_bucket_arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["", "raw/*", "${trim(var.s3_archive_prefix, "/")}/*"]
    }
  }

  statement {
    sid       = "ReadRawIntakeObjects"
    effect    = "Allow"
    actions   = ["s3:GetObject"]
    resources = ["${var.raw_intake_bucket_arn}/${local.raw_key_pattern}"]
  }
}

resource "aws_iam_role" "reconciliation" {
  name_prefix        = "${var.name_prefix}-recon-role-"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume_role.json

  tags = {
    Name = "${var.name_prefix}-recon-role"
  }
}

resource "aws_iam_role_policy" "reconciliation_vpc_logs" {
  name   = "${var.name_prefix}-recon-vpc-logs"
  role   = aws_iam_role.reconciliation.id
  policy = data.aws_iam_policy_document.reconciliation_vpc_logs.json
}

resource "aws_iam_role_policy" "reconciliation_s3_read" {
  name   = "${var.name_prefix}-recon-s3-read"
  role   = aws_iam_role.reconciliation.id
  policy = data.aws_iam_policy_document.reconciliation_s3_read.json
}