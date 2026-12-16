variable "name_prefix" {
  description = "Prefix applied to resource names."
  type        = string
}

variable "bucket_name" {
  description = "Globally unique S3 bucket name for raw transfer intake payloads."
  type        = string
}

variable "force_destroy_bucket" {
  description = "Whether to allow destroying the S3 bucket even when objects exist (useful for dev)."
  type        = bool
  default     = false
}

variable "lambda_timeout_seconds" {
  description = "Worker Lambda timeout in seconds; SQS visibility timeout is set higher than this."
  type        = number
  default     = 30

  validation {
    condition     = var.lambda_timeout_seconds > 0
    error_message = "lambda_timeout_seconds must be greater than 0."
  }
}

variable "message_retention_seconds" {
  description = "SQS message retention period in seconds (default 4 days)."
  type        = number
  default     = 345600
}

variable "dlq_message_retention_seconds" {
  description = "SQS DLQ message retention period in seconds (default 14 days)."
  type        = number
  default     = 1209600
}

variable "max_receive_count" {
  description = "Number of delivery attempts before SQS moves a message to the DLQ."
  type        = number
  default     = 3
}

variable "tags" {
  description = "Additional tags applied to resources in this module."
  type        = map(string)
  default     = {}
}