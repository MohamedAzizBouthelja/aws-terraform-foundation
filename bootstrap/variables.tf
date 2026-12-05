variable "aws_region" {
  description = "AWS region in which to create the state bucket."
  type        = string
  default     = "us-east-1"
}

variable "state_bucket_name" {
  description = "Globally unique S3 bucket name for Terraform state."
  type        = string

  validation {
    condition = (
      length(var.state_bucket_name) >= 3 &&
      length(var.state_bucket_name) <= 63 &&
      can(regex("^[a-z0-9][a-z0-9.-]*[a-z0-9]$", var.state_bucket_name)) &&
      !can(regex("\\.\\.|\\.\\-|\\-\\.", var.state_bucket_name))
    )
    error_message = "The state bucket name must be 3-63 lowercase letters, numbers, dots, or hyphens, start and end with a letter or number, and contain no adjacent dots and hyphens."
  }
}
