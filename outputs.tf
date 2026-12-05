output "app_url" {
  description = "HTTP URL of the application load balancer."
  value       = "http://${aws_lb.main.dns_name}"
}

output "autoscaling_group_name" {
  description = "Name of the web Auto Scaling group."
  value       = aws_autoscaling_group.web.name
}

output "target_group_arn" {
  description = "ARN of the web load balancer target group."
  value       = aws_lb_target_group.web.arn
}

output "aws_region" {
  description = "AWS region containing the foundation."
  value       = var.aws_region
}
