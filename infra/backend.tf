terraform {
  required_version = ">= 1.11"
  required_providers {
    aws = { source = "hashicorp/aws", version = ">= 5.0" }
  }

  backend "s3" {
    bucket       = "aziz-tfstate-30073"
    key          = "foundation/dev/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}
