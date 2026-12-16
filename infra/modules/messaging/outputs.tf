output "raw_intake_bucket_name" {
  description = "Name of the raw intake S3 bucket."
  value       = aws_s3_bucket.raw_intake.bucket
}

output "raw_intake_bucket_arn" {
  description = "ARN of the raw intake S3 bucket."
  value       = aws_s3_bucket.raw_intake.arn
}

output "transfers_queue_url" {
  description = "URL of the main SQS transfers queue."
  value       = aws_sqs_queue.transfers.url
}

output "transfers_queue_arn" {
  description = "ARN of the main SQS transfers queue."
  value       = aws_sqs_queue.transfers.arn
}

output "transfers_dlq_url" {
  description = "URL of the SQS transfers dead-letter queue."
  value       = aws_sqs_queue.transfers_dlq.url
}

output "transfers_dlq_arn" {
  description = "ARN of the SQS transfers dead-letter queue."
  value       = aws_sqs_queue.transfers_dlq.arn
}