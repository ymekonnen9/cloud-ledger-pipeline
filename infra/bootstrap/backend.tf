terraform {
  backend "s3" {
    bucket       = "s3-tfstate-bucket-cloud-ledger-pipeline-in-ohio"
    key          = "bootstrap/terraform.tfstate"
    region       = "us-east-2"
    use_lockfile = true
    encrypt      = true
  }
}