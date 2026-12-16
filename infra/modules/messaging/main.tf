locals {
  common_tags = merge(
    {
      ManagedBy = "terraform"
      Module    = "messaging"
    },
    var.tags
  )

  # SQS visibility timeout must be at least 6x Lambda timeout per AWS guidance.
  sqs_visibility_timeout = max(var.lambda_timeout_seconds * 6, var.lambda_timeout_seconds + 30)
}

resource "aws_s3_bucket" "raw_intake" {
  bucket        = var.bucket_name
  force_destroy = var.force_destroy_bucket

  tags = merge(local.common_tags, {
    Name = "${var.name_prefix}-raw-intake"
  })
}

resource "aws_s3_bucket_versioning" "raw_intake" {
  bucket = aws_s3_bucket.raw_intake.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "raw_intake" {
  bucket = aws_s3_bucket.raw_intake.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_ownership_controls" "raw_intake" {
  bucket = aws_s3_bucket.raw_intake.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_public_access_block" "raw_intake" {
  bucket = aws_s3_bucket.raw_intake.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

data "aws_iam_policy_document" "raw_intake_tls_only" {
  statement {
    sid     = "DenyInsecureTransport"
    effect  = "Deny"
    actions = ["s3:*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    resources = [
      aws_s3_bucket.raw_intake.arn,
      "${aws_s3_bucket.raw_intake.arn}/*",
    ]

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "raw_intake" {
  bucket = aws_s3_bucket.raw_intake.id
  policy = data.aws_iam_policy_document.raw_intake_tls_only.json

  depends_on = [aws_s3_bucket_public_access_block.raw_intake]
}

resource "aws_sqs_queue" "transfers_dlq" {
  name                      = "${var.name_prefix}-transfers-dlq"
  message_retention_seconds = var.dlq_message_retention_seconds
  sqs_managed_sse_enabled   = true

  tags = merge(local.common_tags, {
    Name = "${var.name_prefix}-transfers-dlq"
  })
}

resource "aws_sqs_queue" "transfers" {
  name                       = "${var.name_prefix}-transfers"
  visibility_timeout_seconds = local.sqs_visibility_timeout
  message_retention_seconds  = var.message_retention_seconds
  sqs_managed_sse_enabled    = true

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.transfers_dlq.arn
    maxReceiveCount     = var.max_receive_count
  })

  tags = merge(local.common_tags, {
    Name = "${var.name_prefix}-transfers"
  })
}