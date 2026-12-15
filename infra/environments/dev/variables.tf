variable "aws_region" {
  description = "AWS region for the dev ledger environment"
  type        = string
  default     = "us-east-2"
}

variable "project" {
  description = "Project name used in resource naming"
  type        = string
  default     = "cloud_ledger_pipeline"
}

variable "environment" {
  description = "Environment name used in resource naming"
  type        = string
  default     = "dev"
}

variable "name_prefix" {
  description = "Prefix for messaging, ingress, and compute resources"
  type        = string
  default     = "dev-ledger"
}

variable "raw_intake_bucket_name" {
  description = "Globally unique S3 bucket name for raw transfer intake in dev"
  type        = string
}

variable "s3_archive_prefix" {
  description = "Optional key prefix inside the raw intake S3 bucket"
  type        = string
  default     = ""
}

variable "lambda_zip_path" {
  description = "Path to the packaged Lambda zip relative to infra/environments/dev"
  type        = string
  default     = "../../modules/compute/build/ledger_lambda.zip"
}

variable "db_name" {
  description = "PostgreSQL database name"
  type        = string
  default     = "ledger"
}

variable "db_master_username" {
  description = "PostgreSQL master username"
  type        = string
  default     = "ledger_admin"
}

variable "db_master_password" {
  description = "PostgreSQL master password (set via TF_VAR_db_master_password)"
  type        = string
  sensitive   = true
}

variable "db_instance_class" {
  description = "RDS instance class for dev"
  type        = string
  default     = "db.t4g.micro"
}

variable "db_allocated_storage" {
  description = "RDS gp3 storage in GiB for dev"
  type        = number
  default     = 20
}

variable "db_engine_version" {
  description = "PostgreSQL 18 engine version"
  type        = string
  default     = "18.3"
}

variable "worker_timeout_seconds" {
  description = "Worker Lambda timeout in seconds"
  type        = number
  default     = 30
}

variable "reconciliation_timeout_seconds" {
  description = "Reconciliation Lambda timeout in seconds"
  type        = number
  default     = 60
}

variable "reconciliation_schedule_expression" {
  description = "Schedule expression for reconciliation Lambda in dev"
  type        = string
  default     = "rate(1 hour)"
}

variable "log_retention_days" {
  description = "CloudWatch log retention days in dev"
  type        = number
  default     = 14
}