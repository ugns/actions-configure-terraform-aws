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
