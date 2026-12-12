output "db_instance_id" {
  description = "RDS DB instance identifier"
  value       = aws_db_instance.this.id
}

output "db_address" {
  description = "Private DNS hostname of the RDS instance"
  value       = aws_db_instance.this.address
}

output "db_port" {
  description = "Port number the RDS instance listens on"
  value       = aws_db_instance.this.port
}

output "db_name" {
  description = "Initial database name"
  value       = aws_db_instance.this.db_name
}