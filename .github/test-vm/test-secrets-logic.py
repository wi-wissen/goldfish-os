#!/usr/bin/env python3
"""Check of goldfish_secrets.py that needs no device: without a TPM 2.0 a
secret file is a plain file of root as before.

    python3 .github/test-vm/test-secrets-logic.py
"""

import os
import stat
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "system/usr/lib/goldfish"))
import goldfish_secrets as secrets_store  # noqa: E402


class SecretsLogic(unittest.TestCase):
    def test_without_tpm_plain_file_of_root(self):
        os.environ["GOLDFISH_SECRETS_PLAIN"] = "1"
        try:
            with tempfile.TemporaryDirectory() as root:
                path = os.path.join(root, "config", "server.json")
                self.assertFalse(secrets_store.write(path, b"{}\n"))
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
                self.assertFalse(os.path.exists(path + secrets_store.SUFFIX))
                self.assertEqual(secrets_store.read(path), b"{}\n")
                self.assertTrue(secrets_store.exists(path))
                secrets_store.remove(path)
                self.assertFalse(secrets_store.exists(path))
                self.assertIsNone(secrets_store.read(path))
        finally:
            del os.environ["GOLDFISH_SECRETS_PLAIN"]


if __name__ == "__main__":
    unittest.main()
