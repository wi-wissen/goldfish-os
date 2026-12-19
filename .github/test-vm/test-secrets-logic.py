#!/usr/bin/env python3
"""Checks of goldfish_secrets.py that need no device: when a device may
encrypt (every system on the disk must read the result), and that without a
TPM 2.0 a secret file is a plain file of root as before.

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


def system(root, name, systemd, module=True):
    """A system (deployment) below ROOT with this systemd version."""
    path = os.path.join(root, "deploy", name)
    os.makedirs(os.path.join(path, "usr/lib64/systemd"))
    open(os.path.join(path, f"usr/lib64/systemd/libsystemd-shared-{systemd}.so"), "w").close()
    if module:
        os.makedirs(os.path.join(path, "usr/lib/goldfish"))
        open(os.path.join(path, "usr/lib/goldfish/goldfish_secrets.py"), "w").close()
    return path


class SecretsLogic(unittest.TestCase):
    def reads(self, own, *others):
        with tempfile.TemporaryDirectory() as root:
            own_root = system(root, "aaa.0", own)
            for index, (version, module) in enumerate(others):
                system(root, f"bbb{index}.0", version, module)
            open(os.path.join(root, "deploy", "aaa.0.origin"), "w").close()
            return secrets_store.every_system_reads(os.path.join(root, "deploy", "*.[0-9]*"), own_root)

    def test_one_system(self):
        self.assertTrue(self.reads("262.1-1.fc45"))

    def test_previous_system_without_the_feature(self):
        self.assertFalse(self.reads("262.1-1.fc45", ("262.1-1.fc45", False)))

    def test_previous_system_with_the_feature(self):
        self.assertTrue(self.reads("262.1-1.fc45", ("262.0-1.fc45", True)))
        self.assertTrue(self.reads("261.2-1.fc45", ("261.1-1.fc45", True)))

    def test_previous_systemd_does_not_read_the_new_form(self):
        self.assertFalse(self.reads("262.1-1.fc45", ("261.2-1.fc45", True)))
        self.assertFalse(self.reads("263~rc1-1.fc46", ("261.2-1.fc45", True)))

    def test_older_running_system_newer_one_downloaded(self):
        self.assertTrue(self.reads("261.2-1.fc45", ("262.1-1.fc45", True)))

    def test_no_system_found(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertFalse(secrets_store.every_system_reads(os.path.join(root, "*.[0-9]*"), root))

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
