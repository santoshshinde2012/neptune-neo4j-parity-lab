# Phase 2 stub: a short-lived, IAM-auth-only, encrypted Neptune Database cluster to rerun the parity
# questions against the real engine. Nothing is created unless var.enabled is true.
# Do not apply from CI. See README.md in this folder.

locals {
  count = var.enabled ? 1 : 0
  name  = "parity-lab"
}

resource "aws_neptune_subnet_group" "this" {
  count      = local.count
  name       = "${local.name}-subnets"
  subnet_ids = var.subnet_ids
}

resource "aws_security_group" "neptune" {
  count       = local.count
  name        = "${local.name}-neptune"
  description = "Neptune access for the parity check"
  vpc_id      = var.vpc_id
}

resource "aws_vpc_security_group_ingress_rule" "neptune" {
  for_each                     = var.enabled ? toset(var.allowed_security_group_ids) : toset([])
  security_group_id            = aws_security_group.neptune[0].id
  referenced_security_group_id = each.value
  ip_protocol                  = "tcp"
  from_port                    = 8182
  to_port                      = 8182
}

resource "aws_neptune_cluster" "this" {
  count                               = local.count
  cluster_identifier                  = local.name
  engine                              = "neptune"
  engine_version                      = var.engine_version
  neptune_subnet_group_name           = aws_neptune_subnet_group.this[0].name
  vpc_security_group_ids              = [aws_security_group.neptune[0].id]
  iam_database_authentication_enabled = true
  storage_encrypted                   = true
  backup_retention_period             = 1
  deletion_protection                 = false
  skip_final_snapshot                 = true
  apply_immediately                   = true
}

resource "aws_neptune_cluster_instance" "writer" {
  count              = local.count
  identifier         = "${local.name}-writer"
  cluster_identifier = aws_neptune_cluster.this[0].id
  engine             = "neptune"
  instance_class     = var.instance_class
  apply_immediately  = true
}
