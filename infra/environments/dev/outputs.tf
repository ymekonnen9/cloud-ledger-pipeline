output "vpc_id" {
  description = "Dev VPC ID"
  value       = module.vpc.vpc_id
}

output "db_endpoint" {
  description = "Dev RDS PostgreSQL hostname"
  value       = module.db.db_address
}

output "raw_intake_bucket_name" {
  description = "Dev raw intake S3 bucket name"
  value       = module.messaging.raw_intake_bucket_name
}

output "transfers_queue_url" {
  description = "Dev SQS transfers queue URL"
  value       = module.messaging.transfers_queue_url
}

output "transfers_dlq_url" {
  description = "Dev SQS transfers DLQ URL"
  value       = module.messaging.transfers_dlq_url
}

output "transfers_post_url" {
  description = "Full POST endpoint URL for /transfers in dev."
  value       = module.ingress.transfers_endpoint_url
}
output "worker_function_name" {
  description = "Dev worker Lambda function name"
  value       = module.compute.worker_function_name
}

output "reconciliation_function_name" {
  description = "Dev reconciliation Lambda function name"
  value       = module.compute.reconciliation_function_name
}