# Consumer contract (unreleased)

Run once per ephemeral Linux job with Python 3.9+, AWS CLI v2 and id-token: write. Use a reviewed immutable SHA. No explicit cleanup step is required.

Inputs: broker-role and state-role (required IAM role ARNs), aws-region (required), workload-role (optional primary IAM role ARN), workload-roles (optional JSON object of lowercase logical names to IAM role ARNs). State-only and named-only workloads are supported. All downstream profiles source terraform-broker.

Stable profiles: terraform-state, terraform-workload (if supplied), `terraform-workload-<name>` for additional workloads. terraform-broker is reserved for authentication. Outputs: aws-config-file, aws-shared-credentials-file, broker-profile, state-profile, workload-profile (empty if absent), workload-profiles (JSON mapping of additional names to profile names).

The action exports AWS_CONFIG_FILE, AWS_SHARED_CREDENTIALS_FILE, AWS_REGION, AWS_DEFAULT_REGION, AWS_SDK_LOAD_CONFIG and AWS_EC2_METADATA_DISABLED. No global profile is selected. Consumers must not override these settings or inject ambient credentials. These are job-local paths, not transferable artifacts.

Use identical backend and provider profile names in plan and apply; independently authenticate each job using appropriate plan or deploy role ARNs. IAM and consuming environments enforce authorization. Saved-plan portability and session refresh require live acceptance. Never upload credential files or cache them. Cleanup removes only action-owned files, not external caches or issued sessions. Abrupt termination can prevent cleanup.

## Internal lifecycle pin

The composite references the lifecycle helper at an immutable commit in this repository. When the helper changes, commit the helper first, then update the composite pin in a second commit. Keep the pin unchanged for unrelated changes. Renovate must not advance this self-reference automatically. No release is required for the helper commit.
