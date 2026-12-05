variable "aws_region" {
  description = "AWS region in which to create the foundation."
  type        = string
  default     = "us-east-1"
}

variable "name_prefix" {
  description = "Prefix used to name AWS resources."
  type        = string
  default     = "foundation"
}

variable "instance_type" {
  description = "EC2 instance type for the web Auto Scaling group."
  type        = string
  default     = "t3.micro"
}
