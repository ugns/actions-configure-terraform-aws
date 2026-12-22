"""Temporary offline CLI reproduction; never contacts AWS."""
import os
import sys
import tempfile
import subprocess
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import profiles

class STS(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        body = b'<GetCallerIdentityResponse xmlns="https://sts.amazonaws.com/doc/2011-06-15/"><GetCallerIdentityResult><Arn>arn:aws:sts::123456789012:assumed-role/example/session</Arn><UserId>fake</UserId><Account>123456789012</Account></GetCallerIdentityResult><ResponseMetadata><RequestId>fake</RequestId></ResponseMetadata></GetCallerIdentityResponse>'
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
        print(f"{label}: exit {result.returncode}", flush=True)
        if result.returncode:
            print(result.stderr, flush=True)
    corrected = dict(env, **dict.fromkeys(profiles.AMBIENT, ""))
    corrected["AWS_CA_BUNDLE"] = profiles.system_ca_bundle()
    result = subprocess.run(cmd, env=corrected, capture_output=True, text=True, timeout=30)
    print(f"corrected environment: exit {result.returncode}", flush=True)
    if result.returncode:
        print(result.stderr, flush=True)
    result.check_returncode()
    server.shutdown()
