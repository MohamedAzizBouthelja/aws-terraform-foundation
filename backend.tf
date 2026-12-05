terraform {
  backend "s3" {
    key          = "aws-terraform-foundation/terraform.tfstate"
    use_lockfile = true
    encrypt      = true
  }
}
