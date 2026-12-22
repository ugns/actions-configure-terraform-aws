"""Temporary offline CLI reproduction; never contacts AWS."""
import os
import sys
import tempfile
import subprocess
import threading
import ssl
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import profiles

class STS(BaseHTTPRequestHandler):
    def do_POST(self):
        request = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        body = b'<GetCallerIdentityResponse xmlns="https://sts.amazonaws.com/doc/2011-06-15/"><GetCallerIdentityResult><Arn>arn:aws:sts::123456789012:assumed-role/example/session</Arn><UserId>fake</UserId><Account>123456789012</Account></GetCallerIdentityResult><ResponseMetadata><RequestId>fake</RequestId></ResponseMetadata></GetCallerIdentityResponse>'
        if b"Action=AssumeRole&" in request:
            body = b'<AssumeRoleResponse xmlns="https://sts.amazonaws.com/doc/2011-06-15/"><AssumeRoleResult><Credentials><AccessKeyId>ASIAFAKEEXAMPLE00000</AccessKeyId><SecretAccessKey>fake-downstream-secret</SecretAccessKey><SessionToken>fake-downstream-token</SessionToken><Expiration>2099-01-01T00:00:00Z</Expiration></Credentials><AssumedRoleUser><Arn>arn:aws:sts::123456789012:assumed-role/example/session</Arn><AssumedRoleId>fake:session</AssumedRoleId></AssumedRoleUser></AssumeRoleResult><ResponseMetadata><RequestId>fake</RequestId></ResponseMetadata></AssumeRoleResponse>'
        self.send_response(200)
        self.send_header("Content-Type", "text/xml")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *args):
        pass

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "config").write_text("[profile terraform-broker]\nregion = us-east-1\n")
    (root / "credentials").write_text("[terraform-broker]\naws_access_key_id = AKIAFAKEEXAMPLE00000\naws_secret_access_key = fake-secret-not-real\naws_session_token = fake-token\n")
    server = HTTPServer(("127.0.0.1", 0), STS)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    env = {k:v for k,v in os.environ.items() if not k.startswith("AWS_")}
    env.update(AWS_CONFIG_FILE=str(root / "config"), AWS_SHARED_CREDENTIALS_FILE=str(root / "credentials"), AWS_REGION="us-east-1", AWS_DEFAULT_REGION="us-east-1", AWS_SDK_LOAD_CONFIG="1", AWS_EC2_METADATA_DISABLED="true", AWS_IGNORE_CONFIGURED_ENDPOINT_URLS="true", AWS_MAX_ATTEMPTS="1", NO_PROXY="127.0.0.1")
    subprocess.run(["aws", "--version"], env=env, check=True)
    cmd = ["aws", "sts", "get-caller-identity", "--profile", "terraform-broker", "--output", "json", "--no-cli-pager", "--endpoint-url", f"http://127.0.0.1:{server.server_port}"]
    for label, keys in [("clean", ()), ("all empty", profiles.AMBIENT)] + [(key, (key,)) for key in profiles.AMBIENT]:
        result = subprocess.run(cmd, env=dict(env, **dict.fromkeys(keys, "")), capture_output=True, text=True, timeout=30)
        expected = 255 if "AWS_CA_BUNDLE" in keys else 0
        print(f"{label}: exit {result.returncode} (expected {expected})", flush=True)
        assert result.returncode == expected, label
        if result.returncode:
            print(result.stderr, flush=True)
    corrected = dict(env, **dict.fromkeys(profiles.AMBIENT, ""))
    corrected["AWS_CA_BUNDLE"] = profiles.system_ca_bundle()
    result = subprocess.run(cmd, env=corrected, capture_output=True, text=True, timeout=30)
    print(f"corrected environment: exit {result.returncode}", flush=True)
    if result.returncode:
        print(result.stderr, flush=True)
    result.check_returncode()
    # Explicit endpoint for both the internal AssumeRole and final STS call.
    with (root / "config").open("a") as stream:
        stream.write("\n[profile terraform-state]\nrole_arn = arn:aws:iam::123456789012:role/example\nsource_profile = terraform-broker\nregion = us-east-1\n")
    corrected["AWS_ENDPOINT_URL_STS"] = f"http://127.0.0.1:{server.server_port}"
    corrected["AWS_IGNORE_CONFIGURED_ENDPOINT_URLS"] = "false"
    corrected["HOME"] = tmp
    chain = cmd.copy()
    chain[chain.index("terraform-broker")] = "terraform-state"
    subprocess.run(chain, env=corrected, check=True, timeout=30)
    print("downstream role chaining: passed", flush=True)
    server.shutdown()
    server.server_close()
    cert, key = root / "cert.pem", root / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
    tls = HTTPServer(("127.0.0.1", 0), STS)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    tls.socket = context.wrap_socket(tls.socket, server_side=True)
    threading.Thread(target=tls.serve_forever, daemon=True).start()
    cmd[-1] = f"https://127.0.0.1:{tls.server_port}"
    corrected.pop("AWS_ENDPOINT_URL_STS")
    rejected = subprocess.run(cmd, env=corrected, capture_output=True, text=True, timeout=30)
    assert rejected.returncode != 0 and "SSL validation failed" in rejected.stderr, rejected.stderr
    print("untrusted HTTPS certificate: rejected", flush=True)
    corrected["AWS_CA_BUNDLE"] = str(cert)
    subprocess.run(cmd, env=corrected, check=True, timeout=30)
    print("trusted HTTPS certificate: accepted", flush=True)
    tls.shutdown()
