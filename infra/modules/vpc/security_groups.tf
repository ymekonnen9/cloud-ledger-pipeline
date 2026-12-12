resource "aws_security_group" "lambda" {
  name_prefix = "${local.name_prefix}-lambda-"
  description = "Security group for private VPC Lambda functions"
  vpc_id      = aws_vpc.main.id

  tags = {
    Name = "${local.name_prefix}-lambda-sg"
  }
}

resource "aws_security_group" "rds" {
  name_prefix = "${local.name_prefix}-rds-"
  description = "Security group for isolated RDS PostgreSQL instance"
  vpc_id      = aws_vpc.main.id

  tags = {
    Name = "${local.name_prefix}-rds-sg"
  }
}

resource "aws_vpc_security_group_egress_rule" "lambda_to_rds_postgres" {
  security_group_id            = aws_security_group.lambda.id
  description                  = "Allow Lambdas to connect to RDS PostgreSQL on port 5432"
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  referenced_security_group_id = aws_security_group.rds.id
}

resource "aws_vpc_security_group_egress_rule" "lambda_to_s3_https" {
  security_group_id = aws_security_group.lambda.id
  description       = "Allow Lambdas to reach S3 over HTTPS via the S3 Gateway Endpoint"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  prefix_list_id    = aws_vpc_endpoint.s3.prefix_list_id
}

resource "aws_vpc_security_group_ingress_rule" "rds_from_lambda_postgres" {
  security_group_id            = aws_security_group.rds.id
  description                  = "Allow PostgreSQL traffic strictly from the Lambda security group"
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  referenced_security_group_id = aws_security_group.lambda.id
}