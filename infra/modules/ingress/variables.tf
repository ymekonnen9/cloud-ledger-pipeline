variable "name_prefix" {
  description = "Prefix applied to resource names."
  type        = string
}

variable "transfers_queue_url" {
  description = "URL of the target SQS transfers queue."
  type        = string
}

variable "transfers_queue_arn" {
  description = "ARN of the target SQS transfers queue."
  type        = string
}

variable "stage_name" {
  description = "Deployment stage name (e.g., dev, prod)."
  type        = string
  default     = "dev"
}

variable "tags" {
  description = "Additional tags applied to resources in this module."
  type        = map(string)
  default     = {}
}