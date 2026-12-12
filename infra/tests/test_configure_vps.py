import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "configure_vps", ROOT / "infra/scripts/configure_vps.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ConfigureVpsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_repeat_run_preserves_secrets_and_uses_public_ip(self):
        env = MODULE.configure(self.root, "203.0.113.10")
        before = env.read_bytes()
        MODULE.configure(self.root, "203.0.113.10")
        self.assertEqual(env.read_bytes(), before)
        self.assertIn("SHTAB_PUBLIC_URL=http://203.0.113.10\n", env.read_text("utf-8"))

    def test_rejects_changed_address_and_corrupt_existing_secrets(self):
        MODULE.configure(self.root, "203.0.113.10", 8080)
        with self.assertRaises(ValueError):
            MODULE.configure(self.root, "203.0.113.11", 8080)
        env = self.root / "infra/vps/.env"
        env.write_text("SHTAB_HOST=203.0.113.10\n", "utf-8")
        with self.assertRaises(ValueError):
            MODULE.configure(self.root, "203.0.113.10", 8080)

    def test_rejects_invalid_network_configuration(self):
        for address in ("0.0.0.0", "::1", "example.com", "1.2.3.4; echo x"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                MODULE.configure(self.root, address)
        for port in (0, 65536):
            with self.subTest(port=port), self.assertRaises(ValueError):
                MODULE.configure(self.root, "203.0.113.10", port)


if __name__ == "__main__":
    unittest.main()
