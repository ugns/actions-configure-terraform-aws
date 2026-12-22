"""Job-local profile configuration; AWS tooling owns authentication."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROLE = re.compile(r"arn:(aws(?:-[a-z0-9]+)*):iam::([0-9]{12}):role/((?:[A-Za-z0-9_+=,.@-]+/)*[A-Za-z0-9_+=,.@-]{1,64})")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
REGION = re.compile(r"[a-z]{2}(?:-[a-z0-9]+)+-[0-9]+")
AMBIENT = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
           "AWS_SECURITY_TOKEN", "AWS_PROFILE", "AWS_DEFAULT_PROFILE",
           "AWS_ROLE_ARN", "AWS_WEB_IDENTITY_TOKEN_FILE",
           "AWS_CONTAINER_CREDENTIALS_FULL_URI", "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
           "AWS_CONTAINER_AUTHORIZATION_TOKEN", "AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE",
           "AWS_ENDPOINT_URL", "AWS_ENDPOINT_URL_STS", "AWS_CREDENTIAL_EXPIRATION",
           "AWS_CA_BUNDLE", "AWS_DATA_PATH")

def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate workload name")
        result[key] = value
    return result

def roles(env):
    extra = json.loads(env.get("WORKLOADS", "{}"), object_pairs_hook=unique)
    if not isinstance(extra, dict):
        raise ValueError("workload-roles must be an object")
    result = {"terraform-broker": env["BROKER"], "terraform-state": env["STATE"]}
    if env.get("WORKLOAD"):
        result["terraform-workload"] = env["WORKLOAD"]
    for name, arn in extra.items():
        if not NAME.fullmatch(name):
            raise ValueError("Invalid workload name")
        result["terraform-workload-" + name] = arn
    for arn in result.values():
        if not isinstance(arn, str) or not ROLE.fullmatch(arn):
            raise ValueError("Invalid IAM role ARN")
    if not REGION.fullmatch(env["REGION"]):
        raise ValueError("Invalid AWS region")
    return result

def emit(file, values):
    with open(os.environ[file], "a", encoding="utf-8") as stream:
        for key, value in values.items():
            if "\n" in value or "\r" in value:
                raise ValueError("Invalid environment value")
            stream.write(f"{key}={value}\n")

CA_BUNDLE = Path('/etc/ssl/certs/ca-certificates.crt')


def system_ca_bundle():
    if not CA_BUNDLE.is_file() or not os.access(CA_BUNDLE, os.R_OK) or CA_BUNDLE.stat().st_size == 0:
        raise VerificationError('Ubuntu system CA bundle missing, unreadable or empty')
    return str(CA_BUNDLE)


def prepare():
    mapping = roles(os.environ)
    if not os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL") or not os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN"):
        raise ValueError("GitHub OIDC permission is required")
    os.umask(0o077)
    root = owned_root()
    config, credentials = root / "config", root / "credentials"
    region = os.environ["REGION"]
    config.write_text("".join(f"[profile {name}]\nrole_arn = {arn}\nsource_profile = terraform-broker\nregion = {region}\n\n" for name, arn in mapping.items() if name != "terraform-broker"))
    credentials.touch()
    (root / "roles.json").write_text(json.dumps(mapping))
    emit("GITHUB_ENV", {**dict.fromkeys(set(AMBIENT) | {key for key in os.environ if key.startswith("AWS_ENDPOINT_URL_")}, ""), "AWS_CONFIG_FILE": str(config),
         "AWS_SHARED_CREDENTIALS_FILE": str(credentials), "AWS_CA_BUNDLE": system_ca_bundle(), "AWS_REGION": region,
         "AWS_DEFAULT_REGION": region, "AWS_SDK_LOAD_CONFIG": "1",
         "AWS_EC2_METADATA_DISABLED": "true", "AWS_IGNORE_CONFIGURED_ENDPOINT_URLS": "true",
         "TERRAFORM_AWS_PROFILE_DIR": str(root)})
    emit("GITHUB_OUTPUT", {"config": str(config), "credentials": str(credentials),
         "account": ROLE.fullmatch(mapping["terraform-broker"])[2],
         "workload": "terraform-workload" if "terraform-workload" in mapping else "",
         "profiles": json.dumps({name.removeprefix("terraform-workload-"): name for name in mapping if name.startswith("terraform-workload-")})})


def owned_root():
    root = Path(os.environ["TERRAFORM_AWS_PROFILE_DIR"])
    if root.is_symlink() or root.parent.resolve() != Path(os.environ["RUNNER_TEMP"]).resolve() or not root.name.startswith("terraform-aws-"):
        raise ValueError("Invalid action directory")
    return root

def matches(identity, arn):
    partition, account, role = ROLE.fullmatch(arn).groups()
    prefix = f"arn:{partition}:sts::{account}:assumed-role/{role.split('/')[-1]}/"
    return identity.get("Account") == account and identity.get("Arn", "").startswith(prefix) and bool(identity["Arn"][len(prefix):])

def cli_failure(stderr):
    # Never emit raw CLI output: it can contain credentials or untrusted text.
    for pattern, message in (
        (r"Unable to locate credentials|NoCredentialsError|Partial credentials", "missing or incomplete credentials"),
        (r"config profile .* could not be found|ProfileNotFound", "profile not found"),
        (r"AccessDenied|UnauthorizedOperation", "AWS authorization denied"),
        (r"ExpiredToken", "expired AWS credentials"),
        (r"InvalidClientTokenId|UnrecognizedClientException", "invalid AWS credentials"),
        (r"Unable to parse config|ConfigParseError", "invalid AWS configuration"),
        (r"Invalid CA bundle", "invalid AWS CA bundle"),
        (r"Could not connect to the endpoint|SSL validation failed", "AWS endpoint connection failed"),
    ):
        if re.search(pattern, stderr, re.IGNORECASE):
            return message
    return "unclassified AWS CLI error"


class VerificationError(ValueError):
    """Safe, classified profile verification failure."""


def verify_profile(name, arn):
    print(f"Verifying {name}", flush=True)
    try:
        result = subprocess.run(
            ["aws", "sts", "get-caller-identity", "--profile", name,
             "--output", "json", "--no-cli-pager"],
            check=True, capture_output=True, text=True, timeout=120,
        )
    except subprocess.CalledProcessError as error:
        raise VerificationError(f"{name}: {cli_failure(error.stderr or '')} (exit {error.returncode})") from None
    except subprocess.TimeoutExpired:
        raise VerificationError(f"{name}: AWS CLI timed out") from None
    except OSError:
        raise VerificationError(f"{name}: unable to execute AWS CLI") from None
    try:
        identity = json.loads(result.stdout)
    except ValueError:
        raise VerificationError(f"{name}: invalid AWS identity response") from None
    if not isinstance(identity, dict) or not matches(identity, arn):
        raise VerificationError(f"{name}: unexpected AWS identity")
    print(f"Verified {name}", flush=True)


def verify():
    root = owned_root()
    mapping = json.loads((root / "roles.json").read_text())
    for name, arn in mapping.items():
        verify_profile(name, arn)

if __name__ == "__main__":
    try:
        {"prepare": prepare, "verify": verify}[sys.argv[1]]()
    except VerificationError as error:
        sys.exit(str(error))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError):
        sys.exit("AWS profile operation failed")
