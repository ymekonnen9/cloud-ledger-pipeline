output "current_region"{
  value = data.aws_region.current.region
}
output "vpc_id" {
  description = "ID of the VPC"
  value       = aws_vpc.main.id
}

output "public_subnet_ids" {
  description = "Subnet IDs for the public tier across AZs"
  value       = [for s in aws_subnet.public : s.id]
}

output "private_app_subnet_ids" {
  description = "Subnet IDs for the private app tier across AZs"
  value       = [for s in aws_subnet.private_app : s.id]
}

output "isolated_db_subnet_ids" {
  description = "Subnet IDs for the isolated database tier across AZs"
  value       = [for s in aws_subnet.isolated_db : s.id]
}

output "lambda_security_group_id" {
  description = "Security group ID attached to VPC Lambda functions"
  value       = aws_security_group.lambda.id
}

output "rds_security_group_id" {
  description = "Security group ID attached to the RDS PostgreSQL instance"
  value       = aws_security_group.rds.id
}

output "s3_vpc_endpoint_id" {
  description = "ID of the S3 Gateway VPC endpoint"
  value       = aws_vpc_endpoint.s3.id
}