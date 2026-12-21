# Configure Terraform AWS

A composite action for GitHub OIDC and native AWS role-based profiles. Initial development; not yet live-qualified. Linux ephemeral runners with Python 3.9+ and AWS CLI v2 are the initial target.

Use a reviewed full commit SHA below (replace VERSION_SHA). Grant the job id-token: write and contents: read. Invoke once per job.

```yaml
- uses: ugns/actions-configure-terraform-aws@VERSION_SHA
  with:
    broker-role: ${{ vars.AWS_GITHUB_PLAN_ROLE }}
    state-role: ${{ vars.AWS_TERRAFORM_STATE_PLAN_ROLE }}
    workload-role: ${{ vars.AWS_WORKLOAD_PLAN_ROLE }}
    workload-roles: |
      {"dns": "${{ vars.AWS_DNS_PLAN_ROLE }}"}
    aws-region: us-east-1
# Run Terraform here.
```

The action exports AWS_CONFIG_FILE, AWS_SHARED_CREDENTIALS_FILE, AWS_REGION, AWS_DEFAULT_REGION and AWS_SDK_LOAD_CONFIG. It does not select a global AWS_PROFILE. Use terraform-state for the S3 backend, terraform-workload for the optional primary AWS provider, and terraform-workload-dns for the example aliased provider. Omit both workload inputs for state-only operation. Additional names are lowercase alphanumeric with hyphens.

Use identical profile names and Terraform configuration in plan and apply jobs, selecting different IAM roles in each job. Never transfer credentials or configuration files between jobs. IAM enforces permissions; the action is not an authorization boundary. Saved-plan portability and refresh remain live acceptance tests.

Automatic post-job cleanup removes only action-owned files, not AWS CLI or SDK caches, and does not revoke STS sessions. No explicit cleanup step is required. Abrupt runner termination can prevent post-job cleanup. Persistent runners are not qualified. Broker expiration bounds downstream refresh. Do not run untrusted code in authenticated jobs. See SECURITY.md.
