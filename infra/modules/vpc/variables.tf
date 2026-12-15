variable "project" {
  type        = string
  description = "Project name used in resource naming"
  default     = "cloud_ledger_pipeline"
}

variable "environment" {
  type        = string
  description = "Environment name used in resource naming"
}

variable "vpc_cidr" {
  type        = string
  description = "CIDR block for the VPC"
  default     = "10.0.0.0/16"

  validation {
    condition     = can(cidrhost(var.vpc_cidr, 0)) && cidrhost(var.vpc_cidr, 0) == split("/", var.vpc_cidr)[0]
    error_message = "Must be a valid canonical IPv4 CIDR block (for example, 10.0.0.0/16)."
  }
}

variable "public_subnet_cidrs" {
  type        = list(string)
  description = "List of two IPv4 CIDR blocks for the public subnets across two AZs."
  default     = ["10.0.1.0/24", "10.0.2.0/24"]
}

variable "private_subnet_cidrs" {
  type        = list(string)
  description = "List of two IPv4 CIDR blocks for the private subnets across two AZs."
  default     = ["10.0.11.0/24", "10.0.12.0/24"]
}

variable "isolated_subnet_cidrs" {
  type        = list(string)
  description = "List of two IPv4 CIDR blocks for the isolated subnets across two AZs."
  default     = ["10.0.21.0/24", "10.0.22.0/24"]
}