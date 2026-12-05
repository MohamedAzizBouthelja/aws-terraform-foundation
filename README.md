# AWS Terraform Foundation

This repository provisions a two-AZ VPC, an internet-facing Application Load Balancer, and a private-to-the-ALB Auto Scaling web tier. Terraform state is stored in S3 and uses Terraform's native S3 lockfile (no DynamoDB table).

## Prerequisites

- Terraform 1.10 or later
- AWS CLI configured with credentials for the target account and region
- Permissions to manage VPC, EC2, ELB, Auto Scaling, S3, and SSM resources

## Bootstrap the state bucket

The backend bucket must exist before initializing the application configuration. Create a globally unique bucket name and keep it for the next step:

```sh
terraform -chdir=bootstrap init
terraform -chdir=bootstrap apply -var='state_bucket_name=replace-with-a-globally-unique-name'
```

The bootstrap configuration enables versioning, server-side encryption, and all S3 public-access blocks. It protects the bucket from accidental Terraform deletion. Its state remains local; store that state securely.

## Deploy the application

```sh
cp backend.hcl.example backend.hcl
# Edit backend.hcl and set the bucket name created above.
terraform init -backend-config=backend.hcl
terraform plan
terraform apply
```

The application backend uses S3 `use_lockfile = true`; this requires Terraform 1.10 or later. Do not commit `backend.hcl` or local Terraform state. Set `aws_region`, `name_prefix`, or `instance_type` with `-var` or a local `terraform.tfvars` file if needed.

The ALB URL and Auto Scaling group details are available as outputs:

```sh
terraform output app_url
terraform output autoscaling_group_name
terraform output target_group_arn
```

## Run the instance-failure resilience test

The test records baseline and post-recovery HTTP latency, samples availability while a selected in-service instance is replaced, and reports the observed recovery time. It does not change desired capacity. It intentionally terminates one instance, so run it only against a disposable or approved environment with at least two healthy targets.

```sh
python3 scripts/resilience_test.py \
  --url "$(terraform output -raw app_url)" \
  --region "$(terraform output -raw aws_region)" \
  --autoscaling-group "$(terraform output -raw autoscaling_group_name)" \
  --target-group-arn "$(terraform output -raw target_group_arn)"
```

The script asks for confirmation before terminating an instance. Add `--yes` only for an explicitly authorized unattended run. `--timeout` controls the maximum recovery wait in seconds (default: 600); the AWS CLI must be available and authenticated.

## Tear down

```sh
terraform destroy
```

The state bucket is managed separately. Remove it only after the application has been destroyed and its state is no longer needed; the bootstrap configuration intentionally prevents accidental bucket deletion.
