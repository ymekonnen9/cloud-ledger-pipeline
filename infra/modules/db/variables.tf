variable "project" {
  type    = string
  default = "cloud_ledger_pipeline"
}

variable "environment" {
  type = string
}


variable "isolated_subnet_ids" {
  description = "List of isolated DB subnet IDs spanning at least 2 AZs"
  type        = list(string)
}

variable "rds_security_group_id" {
  description = "Security group ID allowing inbound TCP 5432 from Lambda functions"
  type        = string
}

variable "db_name" {
  description = "Initial PostgreSQL database name created on instance launch"
  type        = string
  default     = "ledger"
}

variable "master_username" {
  description = "Master database username"
  type        = string
  default     = "ledger_admin"
}

variable "master_password" {
  description = "Master database password (pass via sensitive variable or tfvars, never commit)"
  type        = string
  sensitive   = true
}

variable "instance_class" {
  description = "RDS instance class"
  type        = string
  default     = "db.t4g.micro"
}

variable "allocated_storage" {
  description = "Initial allocated EBS storage in GiB"
  type        = number
  default     = 20
}

variable "engine_version" {
  description = "PostgreSQL 18 engine version (e.g., 18.3; verify exact available minor version in us-east-2)"
  type        = string
  default     = "18.3"
}

variable "backup_retention_period" {
  description = "Automated backup retention in days (0 in dev to minimize cost, >0 in prod)"
  type        = number
  default     = 0
}

variable "skip_final_snapshot" {
  description = "Whether to skip a final snapshot on destroy (true in dev, false in prod)"
  type        = bool
  default     = true
}

variable "deletion_protection" {
  description = "Whether to prevent accidental deletion via Terraform/API (false in dev, true in prod)"
  type        = bool
  default     = false
}