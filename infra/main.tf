variable "region" {
  type    = string
  default = "us-east-1"
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project   = "aws-terraform-foundation"
      Owner     = "aziz"
      ManagedBy = "terraform"
    }
  }
}

data "aws_caller_identity" "me" {}

data "aws_availability_zones" "available" {
  state = "available"
}

output "account_arn" {
  value = data.aws_caller_identity.me.arn
}

output "azs" {
  value = slice(data.aws_availability_zones.available.names, 0, 2)
}

module "network" {
  source = "./modules/network"
  name   = "foundation"
  azs    = slice(data.aws_availability_zones.available.names, 0, 2)
}

output "vpc_id" {
  value = module.network.vpc_id
}
