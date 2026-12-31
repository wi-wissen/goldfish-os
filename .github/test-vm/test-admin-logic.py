#!/usr/bin/env python3
"""Checks of the device's administration in goldfish-apply-setup that need no
device: the commands it would run are recorded instead.

    python3 .github/test-vm/test-admin-logic.py
"""

import importlib.machinery
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.dont_write_bytecode = True
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "system/usr/lib/goldfish"))
import goldfish_config as config  # noqa: E402

LONG = "Elf-Zeichen-reichen-nicht"
SHORT = "elf-zeichen"


def load_apply():
    path = os.path.join(REPO, "system/usr/libexec/goldfish/goldfish-apply-setup")
    loader = importlib.machinery.SourceFileLoader("goldfish_apply_setup", path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


class Device:
    """goldfish-apply-setup on a device that only records what happens."""

    def __init__(self, directory):
        self.apply = load_apply()
        self.commands = []       # (command line, stdin)
        self.boot = []           # what was written to the boot menu
        self.apply.PASSWORD_STATE = os.path.join(directory, "password-state.json")
        self.apply.CONFIG_DIR = config.CONFIG_DIR = os.path.join(directory, "config")
        self.apply.run = lambda *command, stdin=None: self.commands.append((command, stdin))
        self.apply.user_exists = lambda name: True
        self.apply.set_boot_menu_password = self.boot.append
        self.apply.set_boot_menu_hash = self.boot.append

    def main(self, *args, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(os, "geteuid", lambda: 0), mock.patch.object(sys, "stdin", io.StringIO(stdin)), \
                redirect_stdout(out), redirect_stderr(err):
            code = self.apply.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def package(self, **topics):
        return self.main("-", stdin=json.dumps({t: dict(data, version=1) for t, data in topics.items()}))

    def passwords(self):
        """What went to chpasswd."""
        return [stdin.strip() for command, stdin in self.commands if command[0] == "chpasswd"]


class Case(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(setattr, config, "CONFIG_DIR", config.CONFIG_DIR)
        self.directory = directory.name
        self.device = Device(self.directory)

    def state(self):
        code, out, _err = self.device.main("--authorize")
        self.assertEqual(code, 0)
        return json.loads(out)


class PasswordLength(Case):
    def test_device_setup_refuses_a_short_password(self):
        code, _out, err = self.device.package(admin={"password": SHORT})
        self.assertEqual(code, 1)
        self.assertIn("12 characters", err)
        self.assertEqual(self.device.commands, [])
        self.assertEqual(self.device.boot, [])

    def test_twelve_characters_are_enough(self):
        self.assertEqual(self.device.package(admin={"password": "zwoelf-stark"})[0], 0)
        self.assertEqual(self.device.passwords(), ["admin:zwoelf-stark"])

    def test_stick_page_refuses_a_short_password(self):
        with open(os.path.join(self.directory, "admin.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "password": SHORT}, f)
        self.assertEqual(self.device.main("--package", self.directory, "admin")[0], 1)
        self.assertEqual(self.device.commands, [])

    def test_state_for_the_hint(self):
        self.assertEqual(self.state(), {})                      # installed before: unknown, so the hint
        self.device.package(admin={"password": LONG})
        self.assertEqual(self.state()["admin"], "long")
        self.assertEqual(os.stat(self.device.apply.PASSWORD_STATE).st_mode & 0o777, 0o600)

    def test_first_boot_takes_the_password_of_an_older_stick(self):
        setup = os.path.join(self.directory, "setup")
        os.mkdir(setup)
        with open(os.path.join(setup, "admin.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "password": SHORT}, f)
        self.assertEqual(self.device.main("--setup", setup)[0], 0)
        self.assertEqual(self.device.passwords(), [f"admin:{SHORT}"])
        self.assertEqual(self.state()["admin"], "short")
        self.assertEqual(self.device.package(admin={"password": SHORT})[0], 1)     # only there

    def test_the_same_length_everywhere(self):
        def number(path, pattern):
            with open(os.path.join(REPO, path), encoding="utf-8") as f:
                return {int(n) for n in re.findall(pattern, f.read())}
        want = {config.ADMIN_PASSWORD_MIN}
        self.assertEqual(want, {12})
        self.assertEqual(number("site/assets/config-core.js", r"ADMIN_PASSWORD_MIN = (\d+)"), want)
        self.assertEqual(number("installer/rootfs/usr/libexec/goldfish-installer/goldfish-installer",
                                r"\$\{#admin\}\" -lt (\d+)"), want)


if __name__ == "__main__":
    unittest.main()
