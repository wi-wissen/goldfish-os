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
import pwd
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.dont_write_bytecode = True
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "system/usr/lib/goldfish"))
import goldfish_config as config  # noqa: E402
import goldfish_passwords as passwords  # noqa: E402

LONG = "Elf-Zeichen-reichen-nicht"
MAIN = "Das-liegt-im-Tresor"
SHORT = "elf-zeichen"


def load_apply():
    path = os.path.join(REPO, "system/usr/libexec/goldfish/goldfish-apply-setup")
    loader = importlib.machinery.SourceFileLoader("goldfish_apply_setup", path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def crypt(password):
    """A password hash as chpasswd makes one (every time another salt)."""
    return subprocess.run(["openssl", "passwd", "-6", password], capture_output=True, text=True, check=True).stdout.strip()


class Device:
    """goldfish-apply-setup on a device that only records what happens;
    chpasswd writes to a shadow file of the test. MAIN and ADMIN: the
    passwords the device has (None: locked, as in the image)."""

    def __init__(self, directory, main=None, admin=None):
        self.apply = load_apply()
        self.commands = []       # (command line, stdin)
        self.boot = []           # what was written to the boot menu
        self.shadow = {"root": crypt(main) if main else "*", "admin": crypt(admin) if admin else "!"}
        passwords.SHADOW = os.path.join(directory, "shadow")
        self.write_shadow()
        self.apply.PASSWORD_STATE = os.path.join(directory, "password-state.json")
        self.apply.CONFIG_DIR = config.CONFIG_DIR = os.path.join(directory, "config")
        self.apply.WALLPAPER = os.path.join(directory, "config", "wallpaper.jpg")
        self.apply.ADMIN_TOOLS = os.path.join(directory, "tools")
        self.apply.run = self.run
        self.apply.user_exists = lambda name: True
        self.apply.set_boot_menu_password = self.boot.append
        self.apply.set_boot_menu_hash = self.boot.append
        self.apply.desktop_changed = lambda: None
        self.apply.check_wallpaper = lambda path: True      # needs GdkPixbuf
        self.apply.start_unit = lambda *args, **kwargs: None
        self.apply.pwd = mock.Mock(getpwnam=lambda name: mock.Mock(pw_gid=os.getgid()), getpwuid=pwd.getpwuid)
        self.apply.os.chown = lambda *args: None

    def write_shadow(self):
        with open(passwords.SHADOW, "w", encoding="utf-8") as f:
            f.writelines(f"{user}:{value}:1:0:99999:7:::\n" for user, value in self.shadow.items())

    def run(self, *command, stdin=None):
        self.commands.append((command, stdin))
        if command[0] == "chpasswd":
            user, value = stdin.rstrip("\n").split(":", 1)
            self.shadow[user] = value if "--encrypted" in command else crypt(value)
            self.write_shadow()

    def opens(self, user, password):
        return passwords.matches(password, passwords.stored_hash(user))

    def main(self, *args, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(os, "geteuid", lambda: 0), mock.patch.object(sys, "stdin", io.StringIO(stdin)), \
                redirect_stdout(out), redirect_stderr(err):
            code = self.apply.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def package(self, **topics):
        return self.main("-", stdin=json.dumps({t: dict(data, version=1) for t, data in topics.items()}))


class Case(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(setattr, config, "CONFIG_DIR", config.CONFIG_DIR)
        self.addCleanup(setattr, passwords, "SHADOW", passwords.SHADOW)
        self.addCleanup(setattr, os, "chown", os.chown)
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
        self.assertTrue(self.device.opens("admin", "zwoelf-stark"))

    def test_stick_page_refuses_a_short_password(self):
        with open(os.path.join(self.directory, "admin.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "password": SHORT}, f)
        self.assertEqual(self.device.main("--package", self.directory, "admin")[0], 1)
        self.assertEqual(self.device.commands, [])

    def test_state_for_the_hint(self):
        self.assertEqual(self.state(), {"same": False})                      # installed before: unknown, so the hint
        self.device.package(admin={"password": LONG})
        self.assertEqual(self.state()["admin"], "long")
        self.assertEqual(os.stat(self.device.apply.PASSWORD_STATE).st_mode & 0o777, 0o640)

    def test_first_boot_takes_the_password_of_an_older_stick(self):
        setup = os.path.join(self.directory, "setup")
        os.mkdir(setup)
        with open(os.path.join(setup, "admin.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "password": SHORT}, f)
        self.assertEqual(self.device.main("--setup", setup)[0], 0)
        self.assertTrue(self.device.opens("admin", SHORT))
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
                                r"\$\{#value\}\" -lt (\d+)"), want)


class TwoPasswords(Case):
    def test_installation_with_both(self):
        self.assertEqual(self.device.package(admin={"password": LONG, "root_password": MAIN})[0], 0)
        self.assertTrue(self.device.opens("admin", LONG) and self.device.opens("root", MAIN))
        self.assertFalse(self.device.opens("root", LONG) or self.device.opens("admin", MAIN))
        self.assertEqual(self.device.boot, [MAIN])              # the boot menu takes the main password
        self.assertEqual(self.state(), {"admin": "long", "root": "long", "same": False})

    def test_installation_with_one(self):
        self.device.package(admin={"password": LONG})
        self.assertTrue(self.device.opens("root", LONG))
        self.assertEqual(self.device.boot, [LONG])
        self.assertTrue(self.state()["same"])
        # Changing either separates them.
        self.device.package(admin={"root_password": MAIN})
        self.assertFalse(self.device.opens("root", LONG))
        self.assertTrue(self.device.opens("admin", LONG))
        self.assertFalse(self.state()["same"])
        self.assertEqual(self.device.boot, [LONG, MAIN])

    def test_a_device_installed_with_the_admin_password_only(self):
        device = Device(self.directory, admin=LONG)
        with mock.patch.object(device.apply.grp, "getgrnam", lambda name: mock.Mock(gr_mem=["admin"])):
            device.apply.migrate_passwords()
        self.assertIn(("gpasswd", "--delete", "admin", "wheel"), [command for command, _stdin in device.commands])
        self.assertTrue(passwords.same() and device.opens("root", LONG))
        self.assertEqual(device.boot, [])                       # the boot menu has it already
        # Only once: the admin password alone changes, the main password stays.
        device.package(admin={"password": "Ein-neues-Passwort"})
        device.commands.clear()
        with mock.patch.object(device.apply.grp, "getgrnam", lambda name: mock.Mock(gr_mem=[])):
            device.apply.migrate_passwords()
        self.assertEqual(device.commands, [])
        self.assertTrue(device.opens("root", LONG))
        self.assertFalse(passwords.same())
        self.assertEqual(device.boot, [])

    def test_never_the_same_again(self):
        device = Device(self.directory, main=MAIN, admin=LONG)
        for admin in ({"password": MAIN}, {"root_password": LONG}, {"password": "Neu-und-gleich", "root_password": "Neu-und-gleich"}):
            self.assertEqual(device.package(admin=admin)[0], 1, admin)
        self.assertEqual(device.commands, [])
        self.assertEqual(device.package(admin={"password": MAIN, "root_password": LONG})[0], 0)    # exchanged
        self.assertTrue(device.opens("admin", MAIN) and device.opens("root", LONG))

    def test_the_same_stick_again_changes_nothing(self):
        self.device.package(admin={"password": LONG})
        before = dict(self.device.shadow)
        code, _out, err = self.device.package(admin={"password": LONG})
        self.assertEqual((code, self.device.shadow), (0, before))
        self.assertIn("still the same", err)

    def test_hashes_of_the_school_server(self):
        admin_hash, main_hash, boot = crypt(LONG), crypt(MAIN), "grub.pbkdf2.sha512.10000." + "AB" * 32 + "." + "CD" * 32
        hashes = {"password_hash": admin_hash, "root_hash": main_hash, "boot_hash": boot}
        self.assertEqual(self.device.package(admin=hashes)[0], 0)
        self.assertEqual(self.device.shadow, {"root": main_hash, "admin": admin_hash})
        self.assertEqual(self.device.boot, [boot])
        # A server that sends no main password changes only the admin password.
        code, _out, _err = self.device.package(admin={"password_hash": crypt("Neu-vom-Server-1"), "boot_hash": boot})
        self.assertEqual(code, 0)
        self.assertEqual(self.device.shadow["root"], main_hash)
        self.assertEqual(self.device.boot, [boot])


class AdminPassword(Case):
    """goldfish-apply-setup --lessons: what the admin password may change."""

    def setUp(self):
        super().setUp()
        self.device = Device(self.directory, main=MAIN, admin=LONG)
        self.desktop = os.path.join(self.device.apply.CONFIG_DIR, "desktop.json")
        config.write_file(self.desktop, {"version": 1, "account_name": "Schule", "daily_restart": "on",
                               "keep_files": {"keep": "on"}})

    def lessons(self, **topics):
        return self.device.main("--lessons", "-", stdin=json.dumps({t: dict(d, version=1) for t, d in topics.items()}))

    def stored(self):
        with open(self.desktop, encoding="utf-8") as f:
            return json.load(f)

    def test_desktop_and_apps(self):
        code, _out, err = self.lessons(desktop={"layout": "dock", "account_name": "Schule", "daily_restart": "on",
                               "keep_files": {"keep": "on"}},
                                       apps={"add": ["https://example.org/any.flatpakref"]})
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.stored(), {"version": 1, "layout": "dock", "account_name": "Schule", "daily_restart": "on",
                               "keep_files": {"keep": "on"}})
        self.assertTrue(os.path.exists(os.path.join(self.device.apply.CONFIG_DIR, "apps.json")))

    def test_fields_of_the_main_password_stay(self):
        for wanted in ({"account_name": "Hallo", "daily_restart": "off", "keep_files": {"keep": "off"}}, {}):
            code, _out, _err = self.lessons(desktop=dict(wanted, layout="dock"))
            self.assertEqual(code, 0)
            self.assertEqual(self.stored(), {"version": 1, "layout": "dock", "account_name": "Schule", "daily_restart": "on",
                               "keep_files": {"keep": "on"}})
        self.assertEqual(self.device.main("--lessons", "--reset", "desktop")[0], 0)
        self.assertEqual(self.stored(), {"version": 1, "account_name": "Schule", "daily_restart": "on",
                               "keep_files": {"keep": "on"}})
        os.remove(self.desktop)
        self.lessons(desktop={"account_name": "Hallo", "daily_restart": "off", "keep_files": {"keep": "off"}})
        self.assertEqual(self.stored(), {"version": 1})

    def test_everything_else_needs_the_main_password(self):
        data = {"device": {"room": "r1", "number": "1", "role": "teacher"}, "network": {}, "rooms": {}, "netdrives": {"services": []},
                "admin": {"password": "Von-jemand-anderem"}, "server": {"key": "A" * 43}}
        for topic, value in data.items():
            for package in ({topic: value}, {topic: value, "desktop": {"layout": "dock"}}):
                self.assertEqual(self.lessons(**package)[0], 1, package)
        directory = os.path.join(self.directory, "stick")
        os.mkdir(directory)
        for args in (["--reset", "classroom"], ["--reset", "desktop", "rooms"], ["--package", directory],
                     ["--package", directory, "desktop", "admin"], ["--package", directory, "classroom"],
                     ["--setup", directory], ["--boot"], ["--printers"], ["--firefox-policy-only"],
                     ["--pair-server", "10.0.0.1", "00" * 32], ["--server", "backup"], ["--server", "distribute", "on"],
                     ["--server", "updates"], ["--server", "restore"], ["--lessons", "-"], []):
            self.assertNotEqual(self.device.main("--lessons", *args)[0], 0, args)
        self.assertEqual(self.device.commands, [])
        self.assertEqual(sorted(os.listdir(self.device.apply.CONFIG_DIR)), ["desktop.json"])
        self.assertEqual(self.stored(), {"version": 1, "account_name": "Schule", "daily_restart": "on",
                               "keep_files": {"keep": "on"}})

    @unittest.skipUnless(os.geteuid() == 0, "needs root")
    def test_stick_is_read_with_the_rights_of_the_caller(self):
        os.chmod(self.directory, 0o755)
        stick, secret = os.path.join(self.directory, "stick"), os.path.join(self.directory, "secret")
        picture = b"\xff\xd8\xff" + b"only root may read this"
        for path, data in ((secret, picture), (os.path.join(self.directory, "apps-secret"), b'{"version": 1}')):
            with open(os.open(path, os.O_WRONLY | os.O_CREAT, 0o600), "wb") as f:
                f.write(data)
        os.mkdir(stick)
        with open(os.path.join(stick, "Desktop.JSON"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "wallpaper": "picture.jpg", "account_name": "Hallo"}, f)
        # The part that runs as another account finds its modules here.
        with open(self.device.apply.__file__, encoding="utf-8") as f:
            script = f.read().replace('"/usr/lib/goldfish"', repr(os.path.dirname(config.__file__)))
        self.device.apply.__file__ = os.path.join(self.directory, "apply")
        with open(self.device.apply.__file__, "w", encoding="utf-8") as f:
            f.write(script)
        nobody = pwd.getpwnam("nobody").pw_uid
        with mock.patch.dict(os.environ, PKEXEC_UID=str(nobody)):
            # A link to a file of root's: refused, and nothing of it appears anywhere.
            os.symlink(secret, os.path.join(stick, "picture.jpg"))
            code, out, err = self.device.main("--lessons", "--package", stick, "desktop")
            self.assertEqual(code, 1)
            self.assertNotIn("only root", out + err)
            self.assertFalse(os.path.exists(self.device.apply.WALLPAPER))
            os.symlink(os.path.join(self.directory, "apps-secret"), os.path.join(stick, "apps.json"))
            self.assertEqual(self.device.main("--lessons", "--package", stick, "apps")[0], 1)
            # An ordinary stick works.
            os.remove(os.path.join(stick, "picture.jpg"))
            with open(os.path.join(stick, "picture.jpg"), "wb") as f:
                f.write(b"\xff\xd8\xffa picture")
            code, out, err = self.device.main("--lessons", "--package", stick, "desktop")
            self.assertEqual((code, err), (0, ""))
            self.assertIn("stay as they are", out)
            self.assertEqual(self.stored(), {"version": 1, "wallpaper": "wallpaper.jpg", "account_name": "Schule",
                                             "daily_restart": "on", "keep_files": {"keep": "on"}})
        with mock.patch.dict(os.environ):
            os.environ.pop("PKEXEC_UID", None)
            self.assertEqual(self.device.main("--lessons", "--package", stick, "desktop")[0], 1)


if __name__ == "__main__":
    unittest.main()
