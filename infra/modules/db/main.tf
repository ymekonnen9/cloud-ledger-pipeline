locals {
  name_prefix = "${var.project}-${var.environment}"
}


resource "aws_db_subnet_group" "this" {
  name_prefix = "${local.name_prefix}-db-subnets-"
  description = "Isolated database subnet group spanning multiple AZs"
  subnet_ids  = var.isolated_subnet_ids

  tags = {
    Name = "${local.name_prefix}-db-subnet-group"
  }
}

resource "aws_db_instance" "this" {
  identifier     = replace("${local.name_prefix}-postgres", "_", "-")
  engine         = "postgres"
  engine_version = var.engine_version
  instance_class = var.instance_class

  allocated_storage = var.allocated_storage
  storage_type      = "gp3"
  storage_encrypted = true

  db_name  = var.db_name
  username = var.master_username
  password = var.master_password

  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [var.rds_security_group_id]
  publicly_accessible    = false
  port                   = 5432

  backup_retention_period    = var.backup_retention_period
  skip_final_snapshot        = var.skip_final_snapshot
  final_snapshot_identifier  = var.skip_final_snapshot ? null : "${local.name_prefix}-final-snapshot"
  deletion_protection        = var.deletion_protection
  auto_minor_version_upgrade = true

  tags = {
    Name = "${local.name_prefix}-postgres"
  }
}