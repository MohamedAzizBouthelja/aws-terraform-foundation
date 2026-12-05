variable "name" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "public_subnet_ids" {
  type = list(string)
}

variable "instance_type" {
  type    = string
  default = "t3.micro"
}

variable "min_size" {
  type    = number
  default = 2
}

variable "max_size" {
  type    = number
  default = 3
}

variable "desired_size" {
  type    = number
  default = 2
}

variable "allowed_cidr" {
  type        = string
  default     = "0.0.0.0/0"
  description = "Qui peut joindre l'ALB (mets ton IP/32 pour restreindre)"
}
