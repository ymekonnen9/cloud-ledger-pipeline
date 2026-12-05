terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~>6.0"
    }
  }

  required_version = ">=1.11"
}

provider "aws" {
  region = "us-east-2"

  tags {
    Project     = "cloud-ledger-pipeline"
    Environment = "dev"
    ManagedBy   = "terraform"
  }
}