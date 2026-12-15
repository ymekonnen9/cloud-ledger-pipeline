module "vpc" {
  source = "../../modules/vpc"

  project     = var.project
  environment = var.environment
}

module "db" {
  source = "../../modules/db"

  project               = var.project
  environment           = var.environment
  isolated_subnet_ids   = module.vpc.isolated_db_subnet_ids
  rds_security_group_id = module.vpc.rds_security_group_id

  db_name           = var.db_name
  master_username   = var.db_master_username
  master_password   = var.db_master_password
  instance_class    = var.db_instance_class
  allocated_storage = var.db_allocated_storage
  engine_version    = var.db_engine_version

  backup_retention_period = 0
  skip_final_snapshot     = true
  deletion_protection     = false
}

module "messaging" {
  source = "../../modules/messaging"

  name_prefix            = var.name_prefix
  bucket_name            = var.raw_intake_bucket_name
  force_destroy_bucket   = true
  lambda_timeout_seconds = var.worker_timeout_seconds
}

module "ingress" {
  source = "../../modules/ingress"

  name_prefix         = var.name_prefix
  transfers_queue_url = module.messaging.transfers_queue_url
  transfers_queue_arn = module.messaging.transfers_queue_arn
  stage_name          = var.environment
}

module "compute" {
  source = "../../modules/compute"

  name_prefix             = var.name_prefix
  deployment_package_path = var.lambda_zip_path

  private_subnet_ids       = module.vpc.private_app_subnet_ids
  lambda_security_group_id = module.vpc.lambda_security_group_id

  raw_intake_bucket_name = module.messaging.raw_intake_bucket_name
  raw_intake_bucket_arn  = module.messaging.raw_intake_bucket_arn
  s3_archive_prefix      = var.s3_archive_prefix
  transfers_queue_arn    = module.messaging.transfers_queue_arn

  db_host     = module.db.db_address
  db_port     = module.db.db_port
  db_name     = module.db.db_name
  db_username = var.db_master_username
  db_password = var.db_master_password

  worker_handler                     = "ledger.worker.lambda_handler"
  reconciliation_handler             = "ledger.reconciliation.reconciliation_handler"
  worker_timeout_seconds             = var.worker_timeout_seconds
  reconciliation_timeout_seconds     = var.reconciliation_timeout_seconds
  reconciliation_schedule_expression = var.reconciliation_schedule_expression
  log_retention_days                 = var.log_retention_days

  depends_on = [module.db]
}