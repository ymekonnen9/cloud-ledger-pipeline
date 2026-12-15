output "worker_function_name" {
  description = "Name of the SQS worker Lambda function"
  value       = aws_lambda_function.worker.function_name
}

output "worker_function_arn" {
  description = "ARN of the SQS worker Lambda function"
  value       = aws_lambda_function.worker.arn
}

output "reconciliation_function_name" {
  description = "Name of the reconciliation auditor Lambda function"
  value       = aws_lambda_function.reconciliation.function_name
}

output "reconciliation_function_arn" {
  description = "ARN of the reconciliation auditor Lambda function"
  value       = aws_lambda_function.reconciliation.arn
}