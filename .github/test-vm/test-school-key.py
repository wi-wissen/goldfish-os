#!/usr/bin/env python3
"""Checks of who holds the school's key in which form (goldfish_school_key,
goldfish-apply-setup, goldfish-classroom-unlock, the school server's
settings), with the real ssh-keygen and without a device.

    python3 .github/test-vm/test-school-key.py
"""

import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for part in ("system/usr/lib/goldfish", "classroom", "server"):
    sys.path.insert(0, os.path.join(REPO, part))
import goldfish_classroom as gc  # noqa: E402
import goldfish_config as config  # noqa: E402
import goldfish_passwords as passwords  # noqa: E402
import goldfish_school_key as school_key  # noqa: E402
import goldfish_server as gs  # noqa: E402
import goldfish_server_classroom as gsc  # noqa: E402

os.environ["GOLDFISH_SECRETS_PLAIN"] = "1"
OLD, NEW, MAIN = "Elf-Zeichen-reichen-nicht", 'Käse mit "Ünfug" $x \\ 12', "Das-liegt-im-Tresor"


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, os.path.join(REPO, path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


admin_logic = load("admin_logic", ".github/test-vm/test-admin-logic.py")


def new_key(directory, name="key"):
    path = os.path.join(directory, name)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", path], check=True)
    with open(path, encoding="ascii") as private, open(path + ".pub", encoding="ascii") as public:
        return private.read(), " ".join(public.read().split()[:2])


class Case(unittest.TestCase):
    ROLE = None
    ROUNDS = 16      # the fewest a device accepts, to save time
    ADMIN = OLD

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = temporary.name
        self.key, self.public = new_key(self.tmp)
        self.other, self.other_public = new_key(self.tmp, "other")
        new_key(self.tmp, "host")
        self.device = admin_logic.Device(self.tmp, main=MAIN, admin=self.ADMIN)
        os.makedirs(config.CONFIG_DIR, exist_ok=True)
        real, folder = config.load_applied, config.CONFIG_DIR
        for target, name, value in (
                (school_key, "CONFIG", os.path.join(folder, "classroom.json")),
                (school_key, "CERTIFICATE", os.path.join(self.tmp, "certificate.pub")),
                (school_key, "HOST_KEY", os.path.join(self.tmp, "host")),
                (school_key, "ASKPASS", os.path.join(REPO, "system/usr/libexec/goldfish/goldfish-askpass")),
                (school_key, "WORK_DIR", self.tmp), (gsc, "WORK_DIR", self.tmp), (school_key, "ROUNDS", self.ROUNDS),
                (config, "load_applied", lambda topic, _dir=None: real(topic, folder)),
                (config, "device_role", lambda _dir=None: (real("device", folder) or {}).get("role") or "pupil")):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.restarts = []
        self.device.apply.classroom_changed = lambda: self.restarts.append(1)
        self.device.apply.set_hostname = lambda name: None
        self.device.apply.write_login_conf = lambda: None
        self.device.apply.write_roles = lambda: None
        self.setup_device(role=self.ROLE)

    def setup_device(self, number="07", role=None):
        config.write_file(os.path.join(config.CONFIG_DIR, "device.json"),
                          {"version": 1, "room": "r204", "number": number, **({"role": role} if role else {})})

    def stick(self, **topics):
        directory = tempfile.mkdtemp(dir=self.tmp)
        for topic, data in topics.items():
            with open(os.path.join(directory, f"{topic}.json"), "w", encoding="utf-8") as f:
                json.dump(dict(data, version=1), f)
        return self.device.main("--package", directory)

    def change(self, current=None, **topics):
        """Device setup's Apply."""
        package = {topic: dict(data, version=1) for topic, data in topics.items()}
        if current is not None:
            package["current_admin_password"] = current
        return self.device.main("-", stdin=json.dumps(package))

    def stored(self):
        with open(school_key.CONFIG, encoding="utf-8") as f:
            return json.load(f)

    def assertLocked(self, password, public=None):
        """Only the encrypted key is stored, and PASSWORD opens it."""
        stored = self.stored()
        self.assertEqual(set(stored), {"version", "school_public_key", "locked_key"})
        self.assertEqual(stored["school_public_key"], public or self.public)
        self.assertEqual(school_key.state_of({"private_key": school_key.unlock(stored["locked_key"], password)})["public"],
                         stored["school_public_key"])


class Format(Case):
    ROUNDS = school_key.ROUNDS

    def test_only_the_password_opens_it(self):
        self.assertGreaterEqual(school_key.ROUNDS, 100)
        locked = school_key.lock(self.key, NEW)
        self.assertNotEqual(locked, self.key)
        for wrong in (OLD, NEW + " ", "", None):
            self.assertIsNone(school_key.unlock(locked, wrong))
        self.assertEqual(config.parse_school_key(school_key.unlock(locked, NEW)), config.parse_school_key(self.key))
        self.assertFalse([name for name in os.listdir(self.tmp) if name.startswith("goldfish-school-key-")])

    def test_the_command_line_shows_no_password(self):
        with mock.patch.object(school_key.subprocess, "run", side_effect=subprocess.run) as run:
            school_key.unlock(school_key.lock(self.key, NEW), NEW)
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            self.assertNotIn(NEW, call.args[0])

    def test_an_open_key_never_counts_as_encrypted(self):
        # Without an answer ssh-keygen stores the key open and reports success.
        with mock.patch.object(school_key, "ASKPASS", "/nonexistent"):
            self.assertIsNone(school_key.lock(self.key, NEW))
        self.assertIsNone(school_key.lock(self.key, ""))

    def test_classroom_json(self):
        locked = school_key.lock(self.key, NEW)
        good = {"version": 1, "school_public_key": self.public, "locked_key": locked}
        config.check_data("classroom", good)
        config.check_data("classroom", dict(good, private_key=self.key))
        config.check_data("classroom", {"version": 1, "school_public_key": self.public})
        config.check_data("classroom", {"version": 1, "private_key": self.key})
        for wrong in ({"school_public_key": self.other_public}, {"private_key": self.other}, {"locked_key": self.key},
                      {"locked_key": locked.replace("A", "B")}, {"locked_key": "x"}, {"more": 1},
                      {"school_public_key": "ssh-ed25519 AAAA"}, {"school_public_key": "ssh-rsa " + self.public.split()[1]}):
            with self.assertRaises(config.ConfigError, msg=str(wrong)[:60]):
                config.check_data("classroom", dict(good, **wrong))
        # Too much work to open is refused before it is opened.
        with mock.patch.object(school_key, "ROUNDS", 1001):
            self.assertIsNone(school_key.lock(self.key, NEW))


class PupilDevice(Case):
    def setUp(self):
        super().setUp()
        code, _out, err = self.stick(classroom={"private_key": self.key}, admin={"password": OLD})
        self.assertEqual((code, err), (0, ""))

    def test_keeps_the_key_only_encrypted(self):
        self.assertLocked(OLD)
        self.assertTrue(school_key.certificate_valid(self.public))
        self.assertFalse(school_key.certificate_valid(self.other_public))
        self.assertEqual(school_key.report(school_key.load()),
                         {"locked": True, "private": False, "usable": False, "certificate": True})

    def test_the_same_stick_again_changes_nothing(self):
        with mock.patch.object(self.device.apply.os.path, "exists", lambda path, real=os.path.exists:
                               path == "/run/goldfish-classroom/known_hosts" or real(path)):
            before, self.restarts[:] = self.stored(), []
            for topics in ({"classroom": {"private_key": self.key}},
                           {"classroom": {"private_key": self.key}, "admin": {"password": OLD}}):
                self.assertEqual(self.stick(**topics)[0], 0)
                self.assertEqual((self.stored(), self.restarts), (before, []))

    def test_new_password_with_the_old_one(self):
        self.assertEqual(self.change(current=OLD, admin={"password": NEW})[0], 0)
        self.assertLocked(NEW)

    def test_a_wrong_old_password_changes_nothing(self):
        before, shadow = self.stored(), dict(self.device.shadow)
        code, _out, err = self.change(current="Das-ist-es-nicht", admin={"password": NEW}, device={"room": "r9", "number": "1"})
        self.assertEqual(code, 1)
        self.assertIn("current admin password is wrong", err)
        self.assertEqual((self.stored(), self.device.shadow), (before, shadow))
        self.assertEqual(config.load_applied("device")["room"], "r204")

    def test_forgotten_password(self):
        code, _out, err = self.change(admin={"password": NEW})
        self.assertEqual(code, 0)
        self.assertIn("does not open with the new admin password", err)
        self.assertEqual(self.stored(), {"version": 1, "school_public_key": self.public})
        self.assertTrue(school_key.certificate_valid(self.public))      # teaching goes on
        self.stick(classroom={"private_key": self.key}, admin={"password": NEW})
        self.assertLocked(NEW)

    def test_the_main_password_alone_leaves_it(self):
        before = self.stored()
        self.assertEqual(self.change(admin={"root_password": "Noch-ein-anderes-1"})[0], 0)
        self.assertEqual(self.stored(), before)

    def test_new_name(self):
        self.assertEqual(self.change(device={"room": "r204", "number": "08"})[0], 0)
        self.assertFalse(school_key.certificate_valid(self.public))     # from the server or with the password
        self.assertEqual(self.change(current=OLD, device={"room": "r204", "number": "09"})[0], 0)
        self.assertTrue(school_key.certificate_valid(self.public))
        self.assertLocked(OLD)

    def test_becomes_the_teacher_pc_and_back(self):
        self.change(current=OLD, device={"room": "r204", "number": "07", "role": "teacher"})
        self.assertIn("private_key", self.stored())
        self.change(device={"room": "r204", "number": "07", "role": "pupil"})
        self.assertLocked(OLD)

    def test_another_school_key(self):
        self.stick(classroom={"private_key": self.other})
        # Nobody typed the password: usable until Klassenraum is opened here.
        self.assertEqual(set(self.stored()), {"version", "school_public_key", "private_key"})
        self.assertTrue(school_key.certificate_valid(self.other_public))
        self.change(admin={"password": NEW})
        self.assertLocked(NEW, self.other_public)

    def test_reset(self):
        self.assertEqual(self.device.main("--reset", "classroom")[0], 0)
        self.assertFalse(os.path.exists(school_key.CONFIG) or os.path.exists(school_key.CERTIFICATE))

    def test_damaged_certificates(self):
        with open(school_key.CERTIFICATE, encoding="ascii") as f:
            good = f.read()
        kind, blob = good.split()
        user = gsc.sign(school_key.host_public(), "x", "r204-07", key=self.key)
        for wrong in ("", "x", f"{kind} {blob[:-12]}AAAAAAAAAAA=", user, school_key.host_public()):
            self.assertFalse(school_key.store_certificate(wrong, self.public), wrong[:40])
        self.assertTrue(school_key.store_certificate(good, self.public))


class FromTheServer(Case):
    """What a school server sends (settings_index, goldfish-server-client)."""

    def answer(self, password, key=None):
        key = key or self.key
        files = {"classroom": {"version": 1, "private_key": key, "school_public_key": school_key.state_of({"private_key": key})["public"],
                               "locked_key": school_key.lock(key, password)}, "network": {"version": 1}}
        with mock.patch.object(gsc.gc, "KEY", "/nonexistent"):
            body, _etag = gs.settings_index(files, None)
        self.assertNotIn("private_key", body.decode())
        self.assertNotIn("classroom", json.loads(body)["files"])
        self.assertIn("classroom", files)      # the caller's data stays
        return json.loads(body)["school_key"]

    def test_a_device_with_the_usable_key(self):
        """A device installed before: the server's encrypted key takes its place."""
        self.stick(classroom={"private_key": self.key})
        self.assertIn("private_key", self.stored())
        self.assertEqual(self.stick(classroom=self.answer(OLD))[0], 0)
        self.assertLocked(OLD)
        self.assertTrue(school_key.certificate_valid(self.public))

    def test_new_password_and_key_together(self):
        self.stick(classroom=self.answer(OLD))
        hashes = {"password_hash": admin_logic.crypt(NEW)}
        self.assertEqual(self.stick(classroom=self.answer(NEW), admin=hashes)[0], 0)
        self.assertLocked(NEW)
        # A new password without its key: the old one opens nothing any more.
        self.stick(admin={"password_hash": admin_logic.crypt(OLD)})
        self.assertEqual(self.stored(), {"version": 1, "school_public_key": self.public})

    def test_a_teacher_pc_keeps_its_key(self):
        self.setup_device(role="teacher")
        self.stick(classroom={"private_key": self.key})
        self.stick(classroom=self.answer(OLD))
        self.assertEqual(set(self.stored()), {"version", "school_public_key", "private_key", "locked_key"})
        # Another school key: once the admin password (or the stick).
        self.stick(classroom=self.answer(OLD, self.other))
        self.assertLocked(OLD, self.other_public)

    def test_host_certificate(self):
        self.stick(classroom=self.answer(OLD))
        self.assertFalse(school_key.certificate_valid(self.public))
        now = datetime.now(timezone.utc)
        seen = {"last_seen": now.isoformat(timespec="seconds"), "inventory": {"name": "r204-07"}}
        old = dict(seen, last_seen=(now - timedelta(days=15)).isoformat(timespec="seconds"))
        public = school_key.host_public()
        with mock.patch.object(gsc, "WORK_DIR", self.tmp), mock.patch.object(gsc, "school_key", lambda: self.key):
            self.assertEqual(gsc.host_certificate(public, "a", {"a": seen, "b": seen})[0], 409)
            self.assertEqual(gsc.host_certificate("x", "a", {"a": seen})[0], 400)
            self.assertEqual(gsc.host_certificate(public, "a", {"a": dict(seen, inventory={"name": "*"})})[0], 400)
            code, answer = gsc.host_certificate(public, "a", {"a": seen, "b": old, "c": dict(seen, inventory={"name": "r1-1"})})
            wrong = gsc.host_certificate(public, "a", {"a": dict(seen, inventory={"name": "r1-1"})})[1]
        self.assertEqual(code, 200)
        self.assertFalse(school_key.store_certificate(wrong["certificate"], self.public))
        self.assertTrue(school_key.store_certificate(answer["certificate"], self.public))
        self.assertTrue(school_key.settled())
        with mock.patch.object(gsc, "WORK_DIR", self.tmp), mock.patch.object(gsc, "school_key", lambda: None):
            self.assertEqual(gsc.host_certificate(public, "a", {"a": seen})[0], 404)


class Klassenraum(Case):
    """goldfish-classroom-unlock: the admin password in the app."""

    def setUp(self):
        super().setUp()
        self.unlock = load("unlock", "classroom/goldfish-classroom-unlock")
        self.unlock.subprocess = mock.Mock(SubprocessError=subprocess.SubprocessError)
        self.unlock.WAIT = 0
        self.unlock.ATTEMPT = os.path.join(self.tmp, "attempt")
        for target, name, value in ((self.unlock.os, "geteuid", lambda: 0),
                                    (self.unlock.os, "execve", self.execve)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def execve(self, path, argv, env):
        self.assertEqual((path, argv), (gc.LIBEXEC + "/goldfish-classroom-link",) * 1 + ([gc.LIBEXEC + "/goldfish-classroom-link"],))
        fd = int(env[gc.KEY_FD])
        self.assertTrue(os.get_inheritable(fd))
        self.assertEqual(os.fstat(fd).st_mode & 0o777, 0o600)
        with open(f"/proc/{os.getpid()}/fd/{fd}", encoding="ascii") as f:
            self.opened = f.read()
        self.assertNotIn(self.typed, str(argv) + str(env))
        os.close(fd)

    def open(self, password):
        """The program with PASSWORD typed; (exit status, public half of the
        opened key or None)."""
        self.opened, self.typed = None, password
        with mock.patch.object(self.unlock, "read_password", lambda: password):
            status = self.unlock.main()
        return (0 if self.opened else status,
                school_key.state_of({"private_key": self.opened})["public"] if self.opened else None)

    def test_pupil_device(self):
        self.assertEqual(self.open(OLD), (5, None))
        self.stick(classroom={"private_key": self.key}, admin={"password": OLD})
        self.assertEqual(self.open(OLD), (0, self.public))
        for wrong in (MAIN, "", OLD.lower()):
            self.assertEqual(self.open(wrong), (3, None))
        self.assertLocked(OLD)

    def test_first_time_after_the_update(self):
        self.stick(classroom={"private_key": self.key})
        self.assertEqual(self.open(MAIN), (3, None))
        self.assertIn("private_key", self.stored())
        self.assertEqual(self.open(OLD), (0, self.public))
        self.assertLocked(OLD)
        self.assertEqual(self.open(OLD), (0, self.public))

    def test_teacher_pc_after_a_new_school_key(self):
        self.stick(classroom={"school_public_key": self.public, "locked_key": school_key.lock(self.key, OLD)})
        self.setup_device(role="teacher")
        self.assertEqual(self.open(OLD), (0, self.public))
        self.assertIn("private_key", self.stored())

    def test_a_new_name_gets_its_certificate(self):
        self.stick(classroom={"private_key": self.key}, admin={"password": OLD})
        self.change(device={"room": "r204", "number": "08"})
        self.assertFalse(school_key.certificate_valid(self.public))
        self.assertEqual(self.open(OLD)[0], 0)
        self.assertTrue(school_key.certificate_valid(self.public))

    def test_password_changed_past_device_setup(self):
        self.stick(classroom={"private_key": self.key}, admin={"password": OLD})
        self.device.shadow["admin"] = admin_logic.crypt(NEW)
        self.device.write_shadow()
        self.assertEqual(self.open(NEW), (4, None))
        self.assertEqual(self.stored(), {"version": 1, "school_public_key": self.public})
        self.stick(classroom={"private_key": self.key})     # read from the stick again
        self.assertEqual(self.open(NEW), (0, self.public))
        self.assertLocked(NEW)

    def test_the_password_is_the_first_line_only(self):
        read, write = os.pipe()
        os.write(write, NEW.encode() + b'\n{"cmd": "x"}\n')
        os.close(write)
        kept = os.dup(0)
        try:
            os.dup2(read, 0)
            self.assertEqual(self.unlock.read_password(), NEW)
            self.assertEqual(os.read(0, 100), b'{"cmd": "x"}\n')
        finally:
            os.dup2(kept, 0)
            os.close(kept)
            os.close(read)


if __name__ == "__main__":
    unittest.main()
