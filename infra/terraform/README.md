# Phase 2 infrastructure stub

This folder holds a disabled Terraform stub for a later, short check against a real Amazon Neptune Database cluster. It is not used by phase 1, and `terraform fmt -check -recursive infra/terraform` checks locally that it is formatted.

With the defaults (`enabled = false`) a plan creates nothing.

When phase 2 starts:

1. Pick a VPC with private subnets in two availability zones and a bastion or runner security group.
2. Set `enabled = true`, `vpc_id`, `subnet_ids` and `allowed_security_group_ids` in a local `terraform.tfvars` (gitignored).
3. Run `terraform init`, `terraform plan`, and apply only after review.
4. Point the Gremlin and openCypher backends at the cluster endpoint with SigV4 signing (not built yet), run the parity report, then `terraform destroy` the same day.

The cluster uses IAM database authentication and storage encryption, has no public access, and keeps one day of backups. Expect hourly instance charges while it runs.
