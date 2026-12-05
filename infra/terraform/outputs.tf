output "endpoint" {
  description = "Writer endpoint, or null when disabled."
  value       = var.enabled ? aws_neptune_cluster.this[0].endpoint : null
}

output "port" {
  description = "Neptune port."
  value       = var.enabled ? aws_neptune_cluster.this[0].port : null
}
