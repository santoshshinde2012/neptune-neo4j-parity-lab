variable "enabled" {
  description = "Create the phase 2 Neptune resources. Leave false unless you mean to spend money."
  type        = bool
  default     = false
}

variable "region" {
  description = "AWS region for the phase 2 check."
  type        = string
  default     = "us-east-1"
}

variable "engine_version" {
  description = "Neptune engine version. Keep in line with PARITY_TARGET_ENGINE."
  type        = string
  default     = "1.5.0.1"
}

variable "instance_class" {
  description = "Smallest instance class that is enough for the synthetic data."
  type        = string
  default     = "db.t4g.medium"
}

variable "subnet_ids" {
  description = "Private subnet IDs in at least two availability zones."
  type        = list(string)
  default     = []
}

variable "allowed_security_group_ids" {
  description = "Security groups (such as a bastion or a CI runner) allowed to reach port 8182."
  type        = list(string)
  default     = []
}

variable "vpc_id" {
  description = "VPC for the cluster security group."
  type        = string
  default     = ""
}
