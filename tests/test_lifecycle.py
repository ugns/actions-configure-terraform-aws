import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import profiles

ROOT = Path(__file__).resolve().parents[1]

class Lifecycle(unittest.TestCase):
    def test_allocate_and_cleanup(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            state, envfile = base / "state", base / "env"
            env = dict(os.environ, RUNNER_TEMP=temp, GITHUB_STATE=str(state), GITHUB_ENV=str(envfile))
            env.pop("TERRAFORM_AWS_PROFILE_DIR", None)
            subprocess.run(["node", str(ROOT / "lifecycle/main.js")], env=env, check=True)
            root = Path(state.read_text().strip().split("=", 1)[1])
            self.assertEqual(root.stat().st_mode & 0o777, 0o700)
            (root / "credentials").write_text("fake")
            unrelated = base / "unrelated"
            unrelated.touch()
            env["STATE_profile_dir"] = str(root)
            env["TERRAFORM_AWS_PROFILE_DIR"] = str(unrelated)
            for _ in range(2):
                subprocess.run(["node", str(ROOT / "lifecycle/post.js")], env=env, check=True)
            self.assertFalse(root.exists())
            self.assertTrue(unrelated.exists())

    def test_mocked_identity_checks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "terraform-aws-test"
            root.mkdir()
            arn = "arn:aws:iam::123456789012:role/example"
            (root / "roles.json").write_text(profiles.json.dumps({"terraform-broker": arn, "terraform-state": arn}))
            with patch.dict(os.environ, {"RUNNER_TEMP": temp, "TERRAFORM_AWS_PROFILE_DIR": str(root)}):
                with patch("profiles.subprocess.run") as run:
                    run.return_value.stdout = '{"Account":"123456789012","Arn":"arn:aws:sts::123456789012:assumed-role/example/session"}'
                    profiles.verify()
                    self.assertEqual(run.call_count, 2)
                    run.return_value.stdout = '{"Account":"000000000000","Arn":"wrong"}'
                    with self.assertRaises(ValueError):
                        profiles.verify()
