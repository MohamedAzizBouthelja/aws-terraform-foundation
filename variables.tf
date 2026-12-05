variable "aws_region" {
  description = "AWS region in which to create the foundation."
  type        = string
  default     = "us-east-1"
}

variable "name_prefix" {
  description = "Prefix used to name AWS resources."
  type        = string
  default     = "foundation"

  validation {
    condition = (
      length(var.name_prefix) <= 28 &&
      can(regex("^[A-Za-z0-9][A-Za-z0-9-]*$", var.name_prefix))
    )
    error_message = "The name prefix must start with a letter or number, contain only letters, numbers, and hyphens, and be at most 28 characters."
  }
}

variable "instance_type" {
  description = "EC2 instance type for the web Auto Scaling group."
  type        = string
  default     = "t3.micro"
}
