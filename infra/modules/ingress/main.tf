data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

locals {
  common_tags = merge(
    {
      ManagedBy = "terraform"
      Module    = "ingress"
    },
    var.tags
  )

  # Queue URL ends with /<account-id>/<queue-name>
  queue_name = element(split("/", var.transfers_queue_url), length(split("/", var.transfers_queue_url)) - 1)
}

data "aws_iam_policy_document" "apigw_assume_role" {
  statement {
    effect = "Allow"

    principals {
      type        = "Service"
      identifiers = ["apigateway.amazonaws.com"]
    }

    actions = ["sts:AssumeRole"]
  }
}

resource "aws_iam_role" "apigw_sqs_send" {
  name               = "${var.name_prefix}-apigw-sqs-send-role"
  assume_role_policy = data.aws_iam_policy_document.apigw_assume_role.json

  tags = merge(local.common_tags, {
    Name = "${var.name_prefix}-apigw-sqs-send-role"
  })
}

data "aws_iam_policy_document" "apigw_sqs_send_policy" {
  statement {
    effect    = "Allow"
    actions   = ["sqs:SendMessage"]
    resources = [var.transfers_queue_arn]
  }
}

resource "aws_iam_role_policy" "apigw_sqs_send" {
  name   = "${var.name_prefix}-apigw-sqs-send-policy"
  role   = aws_iam_role.apigw_sqs_send.id
  policy = data.aws_iam_policy_document.apigw_sqs_send_policy.json
}

resource "aws_api_gateway_rest_api" "transfers" {
  name        = "${var.name_prefix}-transfers-api"
  description = "Direct SQS ingress API for payment ledger transfers."

  endpoint_configuration {
    types = ["REGIONAL"]
  }

  tags = merge(local.common_tags, {
    Name = "${var.name_prefix}-transfers-api"
  })
}

resource "aws_api_gateway_resource" "transfers" {
  rest_api_id = aws_api_gateway_rest_api.transfers.id
  parent_id   = aws_api_gateway_rest_api.transfers.root_resource_id
  path_part   = "transfers"
}

resource "aws_api_gateway_method" "post_transfers" {
  rest_api_id   = aws_api_gateway_rest_api.transfers.id
  resource_id   = aws_api_gateway_resource.transfers.id
  http_method   = "POST"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "sqs_send_message" {
  rest_api_id             = aws_api_gateway_rest_api.transfers.id
  resource_id             = aws_api_gateway_resource.transfers.id
  http_method             = aws_api_gateway_method.post_transfers.http_method
  type                    = "AWS"
  integration_http_method = "POST"
  credentials             = aws_iam_role.apigw_sqs_send.arn
  uri                     = "arn:aws:apigateway:${data.aws_region.current.region}:sqs:path/${data.aws_caller_identity.current.account_id}/${local.queue_name}"
  passthrough_behavior    = "WHEN_NO_MATCH"

  request_parameters = {
    "integration.request.header.Content-Type" = "'application/x-www-form-urlencoded'"
  }

  request_templates = {
    "application/json" = "Action=SendMessage&MessageBody=$util.urlEncode($input.body)"
  }
}

resource "aws_api_gateway_method_response" "post_202" {
  rest_api_id = aws_api_gateway_rest_api.transfers.id
  resource_id = aws_api_gateway_resource.transfers.id
  http_method = aws_api_gateway_method.post_transfers.http_method
  status_code = "202"

  response_models = {
    "application/json" = "Empty"
  }
}

resource "aws_api_gateway_integration_response" "sqs_202" {
  rest_api_id = aws_api_gateway_rest_api.transfers.id
  resource_id = aws_api_gateway_resource.transfers.id
  http_method = aws_api_gateway_method.post_transfers.http_method
  status_code = aws_api_gateway_method_response.post_202.status_code

  response_templates = {
    "application/json" = jsonencode({
      message = "Transfer accepted for asynchronous ledger processing"
    })
  }

  depends_on = [aws_api_gateway_integration.sqs_send_message]
}

resource "aws_api_gateway_deployment" "transfers" {
  rest_api_id = aws_api_gateway_rest_api.transfers.id

  triggers = {
    redeployment = sha1(jsonencode([
      aws_api_gateway_resource.transfers.id,
      aws_api_gateway_method.post_transfers.id,
      aws_api_gateway_integration.sqs_send_message.id,
      aws_api_gateway_integration_response.sqs_202.id,
    ]))
  }

  lifecycle {
    create_before_destroy = true
  }

  depends_on = [
    aws_api_gateway_integration.sqs_send_message,
    aws_api_gateway_integration_response.sqs_202,
  ]
}

resource "aws_api_gateway_stage" "stage" {
  deployment_id = aws_api_gateway_deployment.transfers.id
  rest_api_id   = aws_api_gateway_rest_api.transfers.id
  stage_name    = var.stage_name

  tags = merge(local.common_tags, {
    Name = "${var.name_prefix}-transfers-${var.stage_name}"
  })
}