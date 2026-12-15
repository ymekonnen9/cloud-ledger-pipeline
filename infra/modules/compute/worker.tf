resource "aws_cloudwatch_log_group" "worker" {
  name              = "/aws/lambda/${var.name_prefix}-worker"
  retention_in_days = var.log_retention_days

  tags = {
    Name = "${var.name_prefix}-worker-logs"
  }
}

resource "aws_lambda_function" "worker" {
  function_name = "${var.name_prefix}-worker"
  role          = aws_iam_role.worker.arn
  handler       = var.worker_handler
  runtime       = var.runtime
  memory_size   = var.worker_memory_mb
  timeout       = var.worker_timeout_seconds

  filename         = var.deployment_package_path
  source_code_hash = filebase64sha256(var.deployment_package_path)

  vpc_config {
    subnet_ids         = var.private_subnet_ids
    security_group_ids = [var.lambda_security_group_id]
  }

  environment {
    variables = {
      S3_ARCHIVE_BUCKET = var.raw_intake_bucket_name
      S3_ARCHIVE_PREFIX = var.s3_archive_prefix
      DB_HOST           = var.db_host
      DB_PORT           = tostring(var.db_port)
      DB_NAME           = var.db_name
      DB_USER           = var.db_username
      DB_PASSWORD       = var.db_password
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.worker,
    aws_iam_role_policy.worker_vpc_logs,
    aws_iam_role_policy.worker_sqs_and_s3,
  ]

  tags = {
    Name = "${var.name_prefix}-worker"
  }
}

resource "aws_lambda_event_source_mapping" "sqs_worker" {
  event_source_arn        = var.transfers_queue_arn
  function_name           = aws_lambda_function.worker.arn
  batch_size              = var.sqs_batch_size
  function_response_types = ["ReportBatchItemFailures"]
}