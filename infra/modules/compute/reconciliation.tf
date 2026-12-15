resource "aws_cloudwatch_log_group" "reconciliation" {
  name              = "/aws/lambda/${var.name_prefix}-reconciliation"
  retention_in_days = var.log_retention_days

  tags = {
    Name = "${var.name_prefix}-reconciliation-logs"
  }
}

resource "aws_lambda_function" "reconciliation" {
  function_name = "${var.name_prefix}-reconciliation"
  role          = aws_iam_role.reconciliation.arn
  handler       = var.reconciliation_handler
  runtime       = var.runtime
  memory_size   = var.reconciliation_memory_mb
  timeout       = var.reconciliation_timeout_seconds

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
    aws_cloudwatch_log_group.reconciliation,
    aws_iam_role_policy.reconciliation_vpc_logs,
    aws_iam_role_policy.reconciliation_s3_read,
  ]

  tags = {
    Name = "${var.name_prefix}-reconciliation"
  }
}

resource "aws_cloudwatch_event_rule" "reconciliation_schedule" {
  name                = "${var.name_prefix}-reconciliation-schedule"
  description         = "Periodic schedule invoking ledger reconciliation Lambda"
  schedule_expression = var.reconciliation_schedule_expression

  tags = {
    Name = "${var.name_prefix}-reconciliation-schedule"
  }
}

resource "aws_cloudwatch_event_target" "reconciliation_lambda" {
  rule      = aws_cloudwatch_event_rule.reconciliation_schedule.name
  target_id = "ReconciliationLambda"
  arn       = aws_lambda_function.reconciliation.arn
}

resource "aws_lambda_permission" "allow_eventbridge" {
  statement_id  = "AllowExecutionFromEventBridgeSchedule"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.reconciliation.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.reconciliation_schedule.arn
}