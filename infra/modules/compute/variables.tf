variable "name_prefix" {
  description = "Prefix used for naming Lambda functions, roles, and schedule rules"
  type        = string
}

variable "deployment_package_path" {
  description = "Path to the Linux-built Lambda deployment zip archive"
  type        = string
}

variable "private_subnet_ids" {
  description = "List of private app subnet IDs across at least 2 AZs"
  type        = list(string)
}

variable "lambda_security_group_id" {
  description = "Security group ID attached to both Lambda functions"
  type        = string
}

variable "raw_intake_bucket_name" {
  description = "Name of the raw intake S3 bucket for archiving payloads and auditing"
  type        = string
}

variable "raw_intake_bucket_arn" {
  description = "ARN of the raw intake S3 bucket for least-privilege IAM"
  type        = string
}

variable "s3_archive_prefix" {
  description = "Optional key prefix inside the raw intake S3 bucket"
  type        = string
  default     = ""
}

variable "transfers_queue_arn" {
  description = "ARN of the SQS transfers queue triggering the worker Lambda"
  type        = string
}

variable "db_host" {
  description = "RDS PostgreSQL endpoint hostname"
  type        = string
}

variable "db_port" {
  description = "RDS PostgreSQL port"
  type        = number
  default     = 5432
}

variable "db_name" {
  description = "PostgreSQL database name"
  type        = string
}

variable "db_username" {
  description = "PostgreSQL username"
  type        = string
}

variable "db_password" {
  description = "PostgreSQL password"
  type        = string
  sensitive   = true
}

variable "worker_handler" {
  description = "Python entrypoint handler for the SQS worker Lambda"
  type        = string
  default     = "ledger.worker.lambda_handler"
}

variable "reconciliation_handler" {
  description = "Python entrypoint handler for the reconciliation auditor Lambda"
  type        = string
  default     = "ledger.reconciliation.reconciliation_handler"
}

variable "runtime" {
  description = "AWS Lambda runtime identifier"
  type        = string
  default     = "python3.12"
}

variable "worker_timeout_seconds" {
  description = "Timeout in seconds for the SQS worker Lambda (SQS visibility should be >= 6x)"
  type        = number
  default     = 30
}

variable "reconciliation_timeout_seconds" {
  description = "Timeout in seconds for the reconciliation Lambda"
  type        = number
  default     = 60
}

variable "worker_memory_mb" {
  description = "Memory allocation in MB for the SQS worker Lambda"
  type        = number
  default     = 512
}

variable "reconciliation_memory_mb" {
  description = "Memory allocation in MB for the reconciliation Lambda"
  type        = number
  default     = 512
}

variable "sqs_batch_size" {
  description = "Maximum number of SQS messages passed per worker invocation"
  type        = number
  default     = 10
}

variable "reconciliation_schedule_expression" {
  description = "EventBridge schedule expression for running the reconciliation auditor"
  type        = string
  default     = "rate(1 hour)"
}

variable "log_retention_days" {
  description = "CloudWatch log retention in days for both Lambda log groups"
  type        = number
  default     = 14
}