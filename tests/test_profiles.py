import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from profiles import roles, matches

class Profiles(unittest.TestCase):
    def setUp(self):
        self.arn = "arn:aws:iam::123456789012:role/path/example"
        self.env = {"BROKER": self.arn, "STATE": self.arn, "REGION": "us-east-1"}

    def test_state_only(self):
        self.assertEqual(set(roles(self.env)), {"terraform-broker", "terraform-state"})

    def test_named(self):
        self.env["WORKLOADS"] = '{"dns":"' + self.arn + '"}'
        self.assertIn("terraform-workload-dns", roles(self.env))

    def test_duplicate(self):
        self.env["WORKLOADS"] = '{"dns":"a","dns":"b"}'
        with self.assertRaises(ValueError):
            roles(self.env)

    def test_injection(self):
        self.env["WORKLOADS"] = '{"bad\\nname":"' + self.arn + '"}'
        with self.assertRaises(ValueError):
            roles(self.env)

    def test_identity(self):
        identity = {"Account": "123456789012", "Arn": "arn:aws:sts::123456789012:assumed-role/example/session"}
        self.assertTrue(matches(identity, self.arn))
        identity["Arn"] = identity["Arn"].replace("/example/", "/other/")
        self.assertFalse(matches(identity, self.arn))

class Verification(unittest.TestCase):
    def setUp(self):
        self.arn = "arn:aws:iam::123456789012:role/example"

    def test_cli_errors_are_classified_without_raw_output(self):
        import subprocess
        from unittest.mock import patch
        from profiles import verify_profile
        for raw, expected in [
            ("Unable to locate credentials SECRET", "missing or incomplete credentials"),
            ("AccessDenied SECRET", "AWS authorization denied"),
            ("unknown SECRET", "unclassified AWS CLI error"),
        ]:
            with patch("profiles.subprocess.run", side_effect=subprocess.CalledProcessError(1, "aws", stderr=raw)):
                with self.assertRaises(ValueError) as error:
                    verify_profile("terraform-broker", self.arn)
                self.assertIn(expected, str(error.exception))
                self.assertIn("terraform-broker", str(error.exception))
                self.assertNotIn("SECRET", str(error.exception))

    def test_timeout(self):
        import subprocess
        from unittest.mock import patch
        from profiles import verify_profile
        with patch("profiles.subprocess.run", side_effect=subprocess.TimeoutExpired("aws", 120)):
            with self.assertRaisesRegex(ValueError, "terraform-state: AWS CLI timed out"):
                verify_profile("terraform-state", self.arn)

    def test_identity_mismatch(self):
        from unittest.mock import patch
        from profiles import verify_profile
        with patch("profiles.subprocess.run") as run:
            run.return_value.stdout = '{"Account":"000000000000","Arn":"SECRET"}'
            with self.assertRaisesRegex(ValueError, "^terraform-broker: unexpected AWS identity$"):
                verify_profile("terraform-broker", self.arn)
