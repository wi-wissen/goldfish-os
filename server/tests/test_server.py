#!/usr/bin/python3
"""Unit tests of the school server's service and protocol, without a VM:
the service (server/goldfish-server) runs in this process on port 47110 of
localhost with a temporary state directory, a fake /etc/shadow and a fake
mDNS; the device side (server/goldfish-server-client) talks to it.

    python3 -m unittest server/tests/test_server.py   (or pytest)

Checks: roles from device.json and server.json; pairing with the admin
password (a wrong password pairs nothing, rate limit, also for 300 attempts
at once), pairing with the
school's key in both directions (a wrong key, a server without the key and
two servers with the key pair nothing), reports with last seen, no report
to a server with another certificate, the code and the CSV columns;
settings distribution (only when switched on, only changed files applied,
a second fetch answered 304 by the ETag, the admin password only as its
hashes), a server change that is not followed to an unreachable server or
one with another certificate, the host certificate of the classroom
management from the server, and the backup archive (accounts, files,
restore). The VM test does the
rest (.github/test-vm/server-test.sh).
"""

import base64
import contextlib
import csv
import http.client
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(REPO, part) for part in ("server", "classroom", "system/usr/lib/goldfish")]
import goldfish_config as config  # noqa: E402
import goldfish_server as gs  # noqa: E402


def load_script(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), os.path.join(REPO, "server", name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


server_mod = load_script("goldfish-server")
client_mod = load_script("goldfish-server-client")
PASSWORD = "richtiges Passwort"
ADMIN_PASSWORD = "Nur-fuer-den-Unterricht"
KEY = base64.b64encode(os.urandom(32)).decode()
SERVER_ENTRY = {"name": "r12-01", "host": "", "address": "127.0.0.1", "roles": ["server"], "room": "r12"}


class Side:
    """The configuration of one simulated device."""

    def __init__(self, root, device, server=None):
        self.config_dir = os.path.join(root, "config")
        os.makedirs(self.config_dir)
        config.write_file(os.path.join(self.config_dir, "device.json"), device)
        if server is not None:
            config.write_file(os.path.join(self.config_dir, "server.json"), server, 0o600)

    def load(self, topic, config_dir=None):
        return config.load_applied(topic, self.config_dir)


class SchoolServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        state = os.path.join(cls.tmp, "server-state")
        patches = {"STATE_DIR": state, "TLS_DIR": state + "/tls", "CERT": state + "/tls/server.crt",
                   "KEY": state + "/tls/server.key", "FINGERPRINT_FILE": state + "/fingerprint",
                   "DEVICES": state + "/devices.json", "RUN_DIR": cls.tmp + "/run",
                   "APP_LINK": cls.tmp + "/run/app", "AVAHI_SERVICE": cls.tmp + "/avahi/goldfish-server.service",
                   "CLIENT_DIR": cls.tmp + "/client", "PAIRING": cls.tmp + "/client/pairing.json",
                   "PAIRED_CERT": cls.tmp + "/client/server.crt", "STATUS": cls.tmp + "/server-status.json",
                   "SERVER_SETTINGS": state + "/settings.json", "CHANGE": state + "/change.json",
                   "CLIENT_SETTINGS": cls.tmp + "/client/settings.json", "SHADOW": cls.tmp + "/shadow",
                   "GRUB_USER_CFG": cls.tmp + "/user.cfg", "WIFI_CONNECTION": cls.tmp + "/goldfish-wifi.nmconnection"}
        for name, value in patches.items():
            setattr(gs, name, value)
        hashed, admin_hash = (subprocess.run(["openssl", "passwd", "-6", password], capture_output=True, text=True,
                                             check=True).stdout.strip() for password in (PASSWORD, ADMIN_PASSWORD))
        shadow = os.path.join(cls.tmp, "shadow")
        with open(shadow, "w") as f:
            f.write(f"root:{hashed}:1:0:99999:7:::\nadmin:{admin_hash}:1:0:99999:7:::\n")
        server_mod.SHADOW = shadow
        # The server: r12-01, named in its server.json (the role by the rule).
        cls.server_side = Side(os.path.join(cls.tmp, "s"), {"version": 1, "room": "r12", "number": "01"},
                               {"version": 1, "key": KEY, "server": "r12-01"})
        # The device: server.json without a name (the server is found by the key proof).
        cls.device_side = Side(os.path.join(cls.tmp, "d"), {"version": 1, "room": "r14", "number": "07"},
                               {"version": 1, "key": KEY})
        server_mod.config = mock.Mock(wraps=config)
        server_mod.config.load_applied = cls.server_side.load
        server_mod.config.device_room = lambda: "r12"
        server_mod.config.effective_roles = config.effective_roles
        bind = server_mod.Server.server_activate

        def keep(server):
            cls.server = server
            bind(server)
        with mock.patch.object(server_mod.signal, "signal"), \
                mock.patch.object(server_mod.Server, "server_activate", keep):
            threading.Thread(target=server_mod.serve, daemon=True).start()
            for _ in range(100):
                try:
                    gs.fetch_certificate("127.0.0.1", timeout=1)
                    break
                except gs.ServerError:
                    time.sleep(0.1)
        # The device's status texts follow the user's language; the checks read the German ones
        # whatever language the test runs in.
        cls.german = mock.patch.object(client_mod, "german", return_value=True)
        cls.german.start()

    @classmethod
    def tearDownClass(cls):
        cls.german.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def client(self, side=None, entries=(SERVER_ENTRY,)):
        side = side or self.device_side
        client_mod.config = mock.Mock(wraps=config)
        client_mod.config.load_applied = side.load
        client_mod.config.effective_roles = config.effective_roles
        client_mod.config.server_name = config.server_name
        return mock.patch.object(gs, "discover", return_value=list(entries))

    def forget(self):
        shutil.rmtree(gs.CLIENT_DIR, ignore_errors=True)

    def devices(self):
        with open(gs.DEVICES) as f:
            return json.load(f)

    def fingerprint(self):
        with open(gs.FINGERPRINT_FILE) as f:
            return f.read().strip()

    def test_1_roles(self):
        self.assertEqual(config.effective_roles({"room": "r12", "number": "01"}, {"server": "r12-01"}),
                         {"rule_server": True, "server": True, "cache": False})
        self.assertFalse(config.effective_roles({"room": "r12", "number": "01", "server": False},
                                                {"server": "r12-01"})["server"])
        self.assertTrue(config.effective_roles({"room": "r3", "number": "05", "server": True}, None)["server"])
        self.assertTrue(config.effective_roles({"room": "r3", "number": "05", "cache": True}, None)["cache"])
        self.assertEqual(server_mod.roles(), ["server"])
        with open(gs.AVAHI_SERVICE) as f:
            announcement = f.read()
        self.assertIn("<txt-record>roles=server</txt-record>", announcement)
        self.assertIn("<txt-record>room=r12</txt-record>", announcement)
        self.assertIn("_goldfish-server._tcp", announcement)
        self.assertEqual(oct(os.stat(gs.TLS_DIR).st_mode & 0o777), "0o700")
        self.assertEqual(oct(os.stat(gs.KEY).st_mode & 0o777), "0o600")

    def test_2_code(self):
        code = gs.short_code(self.fingerprint())
        self.assertRegex(code, r"^[A-Z2-7]{4} [A-Z2-7]{4} [A-Z2-7]{4} [A-Z2-7]{4}$")
        self.assertEqual(base64.b32decode(code.replace(" ", "")), bytes.fromhex(self.fingerprint()[:20]))

    def test_11_host_certificate(self):
        """A device whose school key is closed gets its host certificate for
        the classroom management from the server, for its own name only."""
        school_key, classroom = client_mod.school_key, server_mod.gsc
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", self.tmp + "/school"], check=True)
        with open(self.tmp + "/school") as f:
            private = f.read()
        with open(self.tmp + "/school.pub") as f:
            public = " ".join(f.read().split()[:2])
        # The device holds the public key only, the server the usable one.
        config.write_file(self.tmp + "/server-classroom.json", {"version": 1, "private_key": private}, 0o600)
        real_run = subprocess.run

        def run(command, *args, **kwargs):
            return subprocess.CompletedProcess(command, 0, "", "") if command[0] == "systemctl" \
                else real_run(command, *args, **kwargs)

        def report(name):
            with self.client(), mock.patch.object(gs, "inventory", return_value={"name": name, "room": "r99"}), \
                    mock.patch.object(school_key, "device_name", return_value=name), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.paired_by_password()
                self.assertEqual(client_mod.report(), 0)
                return school_key.certificate_valid(public)
        with mock.patch.multiple(school_key, CERTIFICATE=self.tmp + "/host-cert.pub", HOST_KEY=self.tmp + "/host_key",
                                 load=lambda: {"public": public, "private": None, "locked": None}), \
                mock.patch.object(classroom.gc, "CONFIG", self.tmp + "/server-classroom.json"), \
                mock.patch.object(classroom, "WORK_DIR", self.tmp), \
                mock.patch.object(client_mod.subprocess, "run", side_effect=run):
            self.assertTrue(report("r99-01"))
            with open(school_key.CERTIFICATE) as f:
                first = f.read()
            self.assertTrue(report("r99-01"))       # the same one, not signed again
            with open(school_key.CERTIFICATE) as f:
                self.assertEqual(f.read(), first)
            self.assertTrue(report("r99-02"))       # a new name, a new certificate
            # Another device that reports a name in use gets none for it.
            os.remove(school_key.CERTIFICATE)
            with mock.patch.object(gs, "device_id", return_value="ab" * 16):
                self.assertFalse(report("r99-02"))

    def test_3_password(self):
        self.forget()
        with self.client():
            with self.assertRaises(gs.ServerError) as wrong:
                client_mod.pair("127.0.0.1", self.fingerprint(), "falsch")
            self.assertIn("Falsches Hauptpasswort", wrong.exception.german)
            with self.assertRaises(gs.ServerError):     # the admin password pairs nothing
                client_mod.pair("127.0.0.1", self.fingerprint(), ADMIN_PASSWORD)
            self.assertFalse(os.path.exists(gs.PAIRING))
            with self.assertRaises(gs.ServerError):
                client_mod.pair("127.0.0.1", "00" * 32, PASSWORD)
            self.assertFalse(os.path.exists(gs.PAIRING))
            client_mod.pair("127.0.0.1", self.fingerprint(), PASSWORD)
            pairing = json.load(open(gs.PAIRING))
            self.assertEqual((pairing["kind"], pairing["by"], pairing["fingerprint"]),
                             ("server", "password", self.fingerprint()))
            self.assertEqual(oct(os.stat(gs.CLIENT_DIR).st_mode & 0o777), "0o700")
            with mock.patch.object(gs, "inventory", return_value={"name": "r14-07", "room": "r14", "number": "07",
                                                                  "mac_wired": "52:54:00:12:34:56",
                                                                  "image_version": "2026.12.18.9"}):
                self.assertEqual(client_mod.report(), 0)
        entry = [e for e in self.devices().values() if e.get("inventory", {}).get("name") == "r14-07"][0]
        self.assertEqual(entry["inventory"]["mac_wired"], "52:54:00:12:34:56")
        self.assertTrue(entry["last_seen"])
        self.assertNotIn(PASSWORD, open(gs.DEVICES).read())

    def test_4_key(self):
        self.forget()
        with self.client(), mock.patch.object(gs, "inventory", return_value={"name": "r14-07", "room": "r14"}):
            self.assertEqual(client_mod.report(), 0)
        pairing = json.load(open(gs.PAIRING))
        self.assertEqual((pairing["by"], pairing["kind"], pairing["fingerprint"]),
                         ("key", "server", self.fingerprint()))
        self.assertNotIn(KEY, open(gs.PAIRING).read())
        self.assertEqual(json.load(open(gs.STATUS))["last_result"], "ok")
        # A stale address: the server is found again by mDNS and its pinned certificate.
        client_mod.write_json(gs.PAIRING, dict(pairing, address="stale.invalid"), 0o600)
        with self.client(), mock.patch.object(gs, "inventory", return_value={"name": "r14-07", "room": "r14"}):
            self.assertEqual(client_mod.report(), 0)
        self.assertEqual(json.load(open(gs.PAIRING))["address"], "127.0.0.1")

    def test_5_wrong_key_and_two_servers(self):
        self.forget()
        wrong = Side(os.path.join(self.tmp, "w"), {"version": 1, "room": "r14", "number": "08"},
                     {"version": 1, "key": base64.b64encode(os.urandom(32)).decode(), "server": "r12-01"})
        with self.client(wrong):
            self.assertEqual(client_mod.report(), 0)
            with self.assertRaises(gs.ServerError) as error:
                client_mod.key_pair(wrong.load("server"))
        self.assertIn("nicht den Verbindungsschlüssel", error.exception.german)
        self.assertFalse(os.path.exists(gs.PAIRING))
        twice = (SERVER_ENTRY, dict(SERVER_ENTRY, name="r13-01"))
        with self.client(entries=twice):
            with self.assertRaises(gs.ServerError) as error:
                client_mod.key_pair(self.device_side.load("server"))
        self.assertIn("Zwei Schulserver", error.exception.german)
        self.assertFalse(os.path.exists(gs.PAIRING))
        with self.client(entries=()):
            with self.assertRaises(gs.ServerError) as error:
                client_mod.key_pair(self.device_side.load("server"))
        self.assertIn("kein Schulserver", error.exception.german)

    def test_6_server_without_key(self):
        self.forget()
        path = os.path.join(self.server_side.config_dir, "server.json")
        device = os.path.join(self.server_side.config_dir, "device.json")
        with open(path) as f:
            saved = f.read()
        os.remove(path)
        config.write_file(device, {"version": 1, "room": "r12", "number": "01", "server": True})
        try:
            with self.client():
                self.assertEqual(client_mod.report(), 0)
                with self.assertRaises(gs.ServerError) as error:
                    client_mod.key_pair(self.device_side.load("server"))
            self.assertIn("keinen Verbindungsschlüssel", error.exception.german)
            self.assertFalse(os.path.exists(gs.PAIRING))
        finally:
            with open(path, "w") as f:
                f.write(saved)

    def test_7_rate_limit(self):
        self.no_attempts()
        server_mod.FAIL_PER_ADDRESS = 3
        last = None
        with self.client():
            for _ in range(5):
                try:
                    client_mod.pair("127.0.0.1", self.fingerprint(), "falsch")
                except gs.ServerError as error:
                    last = error
        server_mod.FAIL_PER_ADDRESS = 5
        self.assertIn("Zu viele Fehlversuche", last.german)
        # The pairing with the school's key does not depend on it.
        self.forget()
        with self.client(), mock.patch.object(gs, "inventory", return_value={"name": "r14-07"}):
            self.assertEqual(client_mod.report(), 0)
        self.assertEqual(json.load(open(gs.PAIRING))["by"], "key")
        self.no_attempts()

    def no_attempts(self):
        self.server.attempts.attempts = []
        self.server.key_attempts.attempts = []

    def pair_at_once(self, sources, password="falsch", proof=False):
        """One POST /v1/pair (or a wrong /v1/key/finish) from each of SOURCES, all at the same time: the statuses."""
        path = "/v1/key/finish" if proof else "/v1/pair"
        body = {"device_id": "abc", "password": password}
        if proof:
            body = {"device_id": "abc", "device_nonce": "a" * 32, "server_nonce": "b" * 32, "proof": "c" * 64}
        context = ssl.create_default_context()
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        start, statuses, lock = threading.Barrier(len(sources)), [], threading.Lock()

        def one(source):
            start.wait()
            connection = http.client.HTTPSConnection("127.0.0.1", gs.PORT, timeout=40, context=context,
                                                     source_address=(source, 0))
            try:
                connection.request("POST", path, json.dumps(body))
                status = connection.getresponse().status
            except OSError:
                status = 0   # turned away without an answer
            finally:
                connection.close()
            with lock:
                statuses.append(status)
        threads = [threading.Thread(target=one, args=(s,)) for s in sources]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return statuses

    def test_7a_at_once(self):
        """300 wrong admin passwords at the same time: no more are checked than allowed, two at once."""
        checked, running, most, lock = [], [0], [0], threading.Lock()
        real = server_mod.admin_password_ok

        def counting(password):
            with lock:
                checked.append(password)
                running[0] += 1
                most[0] = max(most[0], running[0])
            time.sleep(0.02)
            try:
                return real(password)
            finally:
                with lock:
                    running[0] -= 1
        self.addCleanup(self.no_attempts)
        with mock.patch.object(server_mod, "admin_password_ok", counting):
            self.no_attempts()
            statuses = self.pair_at_once(["127.0.0.1"] * 300)
            self.assertNotIn(200, statuses)
            self.assertEqual(statuses.count(403), server_mod.FAIL_PER_ADDRESS)
            self.assertEqual(len(checked), server_mod.FAIL_PER_ADDRESS)
            self.no_attempts()
            checked.clear()
            statuses = self.pair_at_once([f"127.0.1.{i % 60 + 1}" for i in range(300)])
            self.assertEqual(statuses.count(403), server_mod.FAIL_TOTAL)
            self.assertEqual(len(checked), server_mod.FAIL_TOTAL)
            self.assertLessEqual(most[0], server_mod.PASSWORD_CHECKS)
            # A right password does not use an attempt up.
            self.no_attempts()
            for _ in range(server_mod.FAIL_PER_ADDRESS + 2):
                self.assertEqual(self.pair_at_once(["127.0.0.1"], PASSWORD), [200])

    def test_7b_wrong_proofs(self):
        """Wrong proofs block their own address, not the others and not the admin password."""
        self.no_attempts()
        self.addCleanup(self.no_attempts)
        statuses = self.pair_at_once(["127.0.0.9"] * 30, proof=True)
        self.assertEqual((statuses.count(403), statuses.count(429)), (server_mod.FAIL_PER_ADDRESS,
                                                                      30 - server_mod.FAIL_PER_ADDRESS))
        self.assertEqual(self.pair_at_once(["127.0.0.8"], proof=True), [403])
        self.assertEqual(self.pair_at_once(["127.0.0.9"], PASSWORD), [200])

    def test_8_another_certificate(self):
        self.forget()
        with self.client(), mock.patch.object(gs, "inventory", return_value={"name": "r14-07"}):
            self.assertEqual(client_mod.report(), 0)
        before = json.load(open(gs.STATUS))["last_report"]
        # The pin of another certificate at the same address: nothing is sent.
        other = os.path.join(self.tmp, "other.crt")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                        "-subj", "/CN=x", "-keyout", other + ".key", "-out", other], check=True, capture_output=True)
        pairing = json.load(open(gs.PAIRING))
        with open(other) as f:
            pem = f.read()
        pairing["fingerprint"] = gs.pem_fingerprint(pem)
        client_mod.write_json(gs.PAIRING, pairing, 0o600)
        shutil.copy(other, gs.PAIRED_CERT)
        with self.client(), mock.patch.object(gs, "inventory", return_value={"name": "r14-07"}):
            self.assertEqual(client_mod.report(), 1)
        status = json.load(open(gs.STATUS))
        self.assertEqual(status["last_report"], before)
        self.assertIn("anderes Zertifikat", status["last_error"])

    def test_9a_csv_formulas(self):
        """What a device reports does not become a formula of the table."""
        rows = list(csv.reader(io.StringIO(gs.csv_text([{"name": "r12-02", "model": "=HYPERLINK(1)", "vendor": "+1",
                                                         "cpu": "@SUM(A1)", "ram": " -2"}])), delimiter=";"))
        row = dict(zip(*rows))
        self.assertEqual([row[k] for k in ("name", "model", "vendor", "cpu", "ram")],
                         ["r12-02", "'=HYPERLINK(1)", "'+1", "'@SUM(A1)", "' -2"])

    def test_9_csv_and_config(self):
        text = gs.csv_text([{"name": "r14-07", "room": "r14", "number": "07", "mac_wired": "aa",
                             "date": "2026-12-18"}])
        lines = text.split("\r\n")
        self.assertEqual(lines[0].split(";")[:8], ["name", "room", "number", "mac_wired", "mac_wireless", "serial",
                                                    "date", "image_version"])
        self.assertTrue(lines[1].startswith("r14-07;r14;07;aa;;;2026-12-18;"))
        config.check_data("server", {"version": 1, "key": KEY, "server": "r12-01"})
        config.check_data("server", {"version": 1, "key": KEY})
        for bad in ({"version": 1}, {"version": 1, "key": "generate-me"}, {"version": 1, "key": "abc"},
                    {"version": 1, "key": KEY, "server": "r12 01"}, {"version": 1, "key": KEY, "caches": []}):
            with self.assertRaises(config.ConfigError, msg=bad):
                config.check_data("server", bad)
        config.check_data("device", {"version": 1, "room": "r1", "number": "1", "server": True, "cache": False})
        with self.assertRaises(config.ConfigError):
            config.check_data("device", {"version": 1, "room": "r1", "number": "1", "server": "yes"})

    def paired_by_password(self):
        self.forget()
        with self.client():
            client_mod.pair("127.0.0.1", self.fingerprint(), PASSWORD)
        return json.load(open(gs.PAIRING))

    def test_admin_password_commands(self):
        """goldfish-server-admin --lessons: the devices and pupils' passwords, nothing else."""
        admin = load_script("goldfish-server-admin")
        asked = []

        class Service:
            def ask(self, request):
                asked.append(request)
                if request["command"] == "accounts":
                    return {"accounts": [
                        {"id": "p", "username": "ali", "display_name": "Ali", "groups": ["7a"], "role": "pupil", "locked": False},
                        {"id": "t", "username": "emil", "display_name": "Emil", "groups": [], "role": "teacher", "locked": False}]}
                return {"password": "neu"}
        admin.Service = Service
        admin.devices = lambda: {"devices": []}

        def answers(args, *requests):
            out = io.StringIO()
            with mock.patch.object(admin.sys, "argv", ["goldfish-server-admin", *args]), \
                    mock.patch.object(admin.os, "geteuid", lambda: 0), \
                    mock.patch.object(admin.sys, "stdin", io.StringIO("".join(json.dumps(r) + "\n" for r in requests))), \
                    contextlib.redirect_stdout(out):
                self.assertEqual(admin.main(), 0)
            lines = [json.loads(line) for line in out.getvalue().splitlines()]
            self.assertEqual(lines.pop(0), {"ready": True})
            return lines
        devices, pupils, reset = answers(["--lessons"], {"command": "devices"}, {"command": "pupils"},
                                         {"command": "reset_pupil", "id": "p", "role": "teacher"})
        self.assertEqual(devices, {"devices": []})
        self.assertEqual(pupils, {"pupils": [{"id": "p", "username": "ali", "display_name": "Ali", "groups": ["7a"]}]})
        self.assertEqual(reset, {"password": "neu"})
        self.assertEqual(asked[-1], {"command": "reset_password", "id": "p", "role": "pupil"})
        asked.clear()
        refused = ["accounts", "status", "usage", "create_account", "update_account", "delete_account", "reset_password",
                   "password_list", "import_preview", "import_apply", "export_csv", "create_group", "update_group",
                   "delete_group", "set_school_write", "set_pattern", "open_folder", "fix_folders", "beste_status",
                   "beste_start", "beste_apply", "tablets_status", "tablets_put", "tablets_add", "anything", None, ["power"]]
        for command, answer in zip(refused, answers(["--lessons"], *({"command": c, "id": "p"} for c in refused))):
            self.assertTrue(answer.get("main_password"), command)
        self.assertTrue(answers(["--lessons"], ["not", "an", "object"])[0]["main_password"])
        self.assertEqual(asked, [])
        self.assertEqual(answers([], {"command": "reset_password", "id": "t"}), [{"password": "neu"}])   # main password
        # --lessons takes no command of Device setup's page Server.
        with mock.patch.object(admin.sys, "argv", ["goldfish-server-admin", "--lessons", "backup"]), \
                mock.patch.object(admin.os, "geteuid", lambda: 0), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(admin.main(), 2)

    def test_10_settings(self):
        side = self.server_side.config_dir
        config.write_file(os.path.join(side, "desktop.json"),
                          {"version": 1, "bookmarks": [{"title": "Schule", "url": "https://schule.example/"}]})
        config.write_file(os.path.join(side, "network.json"), {"version": 1, "wifi": {"ssid": "Schule-Neu"}})
        with open(gs.WIFI_CONNECTION, "w") as f:
            f.write("[wifi]\nssid=Schule-Neu\n\n[wifi-security]\nkey-mgmt=wpa-psk\npsk=\\sgeheim\\\\wlan\n")
        with open(gs.GRUB_USER_CFG, "w") as f:
            f.write("GRUB2_PASSWORD=grub.pbkdf2.sha512.10000." + "AB" * 32 + "." + "CD" * 32 + "\n")
        pairing = self.paired_by_password()
        applied = []

        def fake_apply(command, **_kwargs):
            directory = command[2]
            applied.append({name: json.load(open(os.path.join(directory, name)))
                            for name in sorted(os.listdir(directory))})
            return subprocess.CompletedProcess(command, 0, "", "")
        client_mod.SETTINGS_TMP = self.tmp
        with mock.patch.object(client_mod.subprocess, "run", side_effect=fake_apply):
            # Switched off: nothing.
            self.assertEqual(client_mod.sync_settings(pairing), 0)
            self.assertEqual(applied, [])
            self.assertEqual(json.load(open(gs.STATUS))["settings"], "off")
            gs_settings = {"distribute": True}
            config.write_file(gs.SERVER_SETTINGS, gs_settings)
            self.assertEqual(client_mod.sync_settings(pairing), 0)
            self.assertEqual(sorted(applied[0]), ["admin.json", "desktop.json", "network.json"])
            self.assertEqual(applied[0]["network.json"]["wifi"], {"ssid": "Schule-Neu", "password": " geheim\\wlan"})
            admin = applied[0]["admin.json"]
            self.assertNotIn("password", admin)
            self.assertTrue(admin["password_hash"].startswith("$6$"))
            # Both passwords, each its own hash; the main one beside the files
            # for the tablets, which refuse an admin.json with an unknown key.
            self.assertEqual({admin["password_hash"], admin["root_hash"]},
                             {line.split(":")[1] for line in open(gs.SHADOW)})
            index = json.loads(gs.settings_index({"admin": admin}, None)[0])
            self.assertEqual(sorted(index["files"]["admin"]), ["boot_hash", "password_hash", "version"])
            self.assertEqual(index["root_hash"], admin["root_hash"])
            config.check_data("admin", admin)
            config.check_data("network", applied[0]["network.json"])
            for name in ("device.json", "server.json"):
                self.assertNotIn(name, applied[0])
            # The same settings again: 304, nothing applied.
            self.assertEqual(client_mod.sync_settings(pairing), 0)
            self.assertEqual(len(applied), 1)
            # One changed file: only that one.
            config.write_file(os.path.join(side, "desktop.json"), {"version": 1})
            self.assertEqual(client_mod.sync_settings(pairing), 0)
            self.assertEqual(sorted(applied[1]), ["desktop.json"])
        self.assertNotIn(PASSWORD, open(gs.CLIENT_SETTINGS).read())
        # A device that is not paired gets nothing.
        status, _data = gs.call("127.0.0.1", self.fingerprint(), open(gs.PAIRED_CERT).read(), "GET",
                                "/v1/settings", token="unknown")
        self.assertEqual(status, 401)
        os.remove(gs.SERVER_SETTINGS)

    def test_11_change_not_followed(self):
        pairing = self.paired_by_password()
        inventory = {"name": "r14-07", "room": "r14"}
        for address, fingerprint, reason in (("127.0.0.2", "ab" * 32, "anderes Zertifikat"),
                                             ("192.0.2.1", "ab" * 32, "nicht erreichbar")):
            config.write_file(gs.CHANGE, {"address": address, "fingerprint": fingerprint})
            with self.client(), mock.patch.object(gs, "inventory", return_value=inventory), \
                    mock.patch.object(gs, "fetch_certificate", side_effect=(
                        lambda a, timeout=8: open(gs.CERT).read() if a == "127.0.0.2" else
                        (_ for _ in ()).throw(gs.unreachable(a, "timed out")))):
                self.assertEqual(client_mod.report(), 0)
            self.assertEqual(json.load(open(gs.PAIRING))["fingerprint"], pairing["fingerprint"])
            status = json.load(open(gs.STATUS))
            self.assertEqual(status["change_address"], address)
            self.assertIn(reason, status["change_error"])
        os.remove(gs.CHANGE)

    def admin_helper(self, data):
        """The root helper with its paths in the test's directory: the
        folders in DATA (named goldfish, as on the server), systemctl,
        goldfish-apply-setup and chcon only recorded."""
        admin = load_script("goldfish-server-admin")
        admin.config = mock.Mock(wraps=config)
        admin.config.load_applied = self.server_side.load
        admin.config.effective_roles = config.effective_roles
        state = gs.STATE_DIR
        calls = []
        real_run = subprocess.run

        def run(command, *args, **kwargs):
            if command[0] == "tar":
                return real_run(command, *args, **kwargs)
            calls.append(command)
            return subprocess.CompletedProcess(command, 0, "", "")
        patches = [mock.patch.object(admin.gan, "STORE", state + "/android.json"),
                   mock.patch.object(admin.ga, "STORE", state + "/accounts.json"),
                   mock.patch.object(admin.ga, "AUDIT_LOG", state + "/audit.log"),
                   mock.patch.object(admin.ga, "USAGE", state + "/usage.json"),
                   mock.patch.object(admin.ga, "DATA", data),
                   mock.patch.object(admin.gsa, "SESSIONS", state + "/sessions.json"),
                   mock.patch.object(admin.subprocess, "run", side_effect=run),
                   mock.patch.object(admin.gsa.subprocess, "run", side_effect=run)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        return admin, calls

    def make_archive(self, admin, files):
        path = os.path.join(self.tmp, f"backup-{files}.tar.gz")
        with open(path, "wb") as out:
            admin.backup(out, files=files)
        listing = subprocess.run(["tar", "-tzf", path], capture_output=True, text=True, check=True).stdout.split()
        return path, listing

    def test_12_backup_archive(self):
        data = os.path.join(self.tmp, "srv-old", "goldfish")
        os.makedirs(os.path.join(data, "eigene", "anna.schmidt"))
        os.makedirs(os.path.join(data, "gruppen", "7a"))
        with open(os.path.join(data, "eigene", "anna.schmidt", "Aufsatz.odt"), "wb") as f:
            f.write(b"Inhalt")
        os.chmod(os.path.join(data, "eigene", "anna.schmidt", "Aufsatz.odt"), 0o600)
        os.makedirs(os.path.join(data, ".goldfish-restore-abc"))   # a restore that runs elsewhere
        store = {"version": 1, "pattern": "{vorname}.{nachname}", "school_write": "teachers",
                 "next_uid": 200001, "next_gid": 300101,
                 "accounts": [{"id": "a1", "username": "anna.schmidt", "role": "pupil", "uid": 200000,
                               "groups": ["g1"], "password_hash": "$y$x", "nt_hash": "00" * 16}],
                 "groups": [{"id": "g1", "name": "7a", "share": "7a", "gid": 300100, "folder": True,
                             "kind": "class", "write": "all"}]}
        os.makedirs(gs.STATE_DIR, exist_ok=True)
        with open(os.path.join(gs.STATE_DIR, "accounts.json"), "w") as f:
            json.dump(store, f)
        admin, _calls = self.admin_helper(data)
        lists = {"version": 1, "apps": [{"package": "org.example.app", "source": "fdroid"}]}
        admin.gan.put(lists)

        path, listing = self.make_archive(admin, files=False)
        self.assertEqual(listing[0], admin.MANIFEST)
        self.assertIn("server/devices.json", listing)
        self.assertIn("accounts/accounts.json", listing)
        self.assertFalse([n for n in listing if n.startswith("goldfish/")])
        self.assertFalse([n for n in listing if n.endswith(("server.json", "device.json"))])
        content = subprocess.run(["tar", "-xzOf", path], capture_output=True, check=True).stdout
        self.assertNotIn(KEY.encode(), content)
        self.assertNotIn(PASSWORD.encode(), content)

        path, listing = self.make_archive(admin, files=True)
        self.assertEqual(listing[0], admin.MANIFEST)
        self.assertIn("goldfish/eigene/anna.schmidt/Aufsatz.odt", listing)
        self.assertFalse([n for n in listing if ".goldfish-restore-" in n])

        # A restore on another server: its files go, the archive's take their place.
        new = os.path.join(self.tmp, "srv-new", "goldfish")
        os.makedirs(os.path.join(new, "eigene", "alt"))
        os.remove(os.path.join(gs.STATE_DIR, "accounts.json"))
        os.remove(os.path.join(gs.STATE_DIR, "android.json"))
        admin, calls = self.admin_helper(new)
        # A name in the archive that would lead elsewhere: refused before anything changes.
        for where, key, value in (("accounts", "username", "../../etc"), ("groups", "dir", "../../../etc")):
            broken = json.loads(json.dumps(store))
            broken[where][0][key] = value
            unpacked = tempfile.mkdtemp(dir=self.tmp)
            subprocess.run(["tar", "-xzf", path, "-C", unpacked], check=True)
            with open(os.path.join(unpacked, "accounts", "accounts.json"), "w") as f:
                json.dump(broken, f)
            subprocess.run(["tar", "-czf", unpacked + ".tar.gz", "-C", unpacked, "."], check=True)
            with open(unpacked + ".tar.gz", "rb") as source, self.assertRaisesRegex(admin.Failure, "cannot be used .*1: "):
                admin.restore(source)
            self.assertNotIn(["systemctl", "stop", "goldfish-server.service"], calls)
            self.assertFalse(os.path.exists(os.path.join(gs.STATE_DIR, "accounts.json")))
            self.assertEqual(os.listdir(new), ["eigene"])
        with open(os.path.join(self.tmp, "not-a-backup"), "wb") as f:
            f.write(b"not an archive")
        with open(os.path.join(self.tmp, "not-a-backup"), "rb") as source, self.assertRaises(admin.Failure):
            admin.restore(source)
        self.assertTrue(os.path.isdir(os.path.join(new, "eigene", "alt")))
        self.assertFalse(os.path.exists(os.path.join(gs.STATE_DIR, "accounts.json")))
        self.assertEqual(sorted(os.listdir(new)), ["eigene"])
        with open(path, "rb") as source:
            admin.restore(source)
        restored = os.path.join(new, "eigene", "anna.schmidt", "Aufsatz.odt")
        with open(restored, "rb") as f:
            self.assertEqual(f.read(), b"Inhalt")
        self.assertEqual(os.stat(restored).st_mode & 0o777, 0o600)
        self.assertFalse(os.path.exists(os.path.join(new, "eigene", "alt")))
        self.assertEqual(sorted(os.listdir(new)), ["eigene", "gruppen"])
        with open(os.path.join(gs.STATE_DIR, "accounts.json")) as f:
            self.assertEqual(json.load(f)["accounts"][0]["username"], "anna.schmidt")
        self.assertEqual(admin.gan.load(), lists)   # the tablets' apps and kiosk
        self.assertIn(["systemctl", "stop", "goldfish-server.service"], calls)
        self.assertEqual(calls[-1], ["systemctl", "start", "goldfish-server.service"])

        # Without files the files there stay.
        path, _listing = self.make_archive(admin, files=False)
        with open(os.path.join(new, "gruppen", "7a", "neu.txt"), "w") as f:
            f.write("bleibt")
        with open(path, "rb") as source:
            admin.restore(source)
        self.assertTrue(os.path.exists(os.path.join(new, "gruppen", "7a", "neu.txt")))
        os.remove(os.path.join(gs.STATE_DIR, "accounts.json"))
        os.remove(os.path.join(gs.STATE_DIR, "android.json"))

    def test_13_remove_a_device(self):
        """A removed device gets nothing any more, is no cache, and no backup brings it back; then the steps."""
        for name in ("alt", "neu"):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", f"{self.tmp}/rekey-{name}"], check=True)
        admin, _calls = self.admin_helper(os.path.join(self.tmp, "srv-remove", "goldfish"))
        caches = os.path.join(gs.STATE_DIR, "caches.json")
        for patch in (mock.patch.object(server_mod.gc, "CACHES_ON_SERVER", caches),
                      mock.patch.object(admin.rekey, "REMOVED", os.path.join(gs.STATE_DIR, "removed.json")),
                      mock.patch.object(admin.rekey, "config", admin.config)):
            patch.start()
            self.addCleanup(patch.stop)
        side = self.server_side.config_dir
        config.write_file(gs.SERVER_SETTINGS, {"distribute": True})
        self.addCleanup(os.remove, gs.SERVER_SETTINGS)
        config.write_file(os.path.join(side, "network.json"), {"version": 1, "wifi": {"ssid": "Schule"}})

        def wifi(password):
            with open(gs.WIFI_CONNECTION, "w") as f:
                f.write(f"[wifi]\nssid=Schule\n\n[wifi-security]\npsk={password}\n")
        wifi("altes-wlan")
        pairing = self.paired_by_password()

        def ask(method, path, body=None):
            with open(gs.PAIRED_CERT) as f:
                return gs.call("127.0.0.1", self.fingerprint(), f.read(), method, path, body, token=pairing["token"])[0]
        device = gs.device_id()
        # On this computer the server and the device are one: the entry is only the device's here.
        entry = self.server.devices.data[device]
        self.assertTrue(entry.pop("self"))
        self.addCleanup(self.server.devices.own, {"device_id": device, "name": "r12-01"})
        server_mod.gc.announce(device, {"name": "r14-07", "address": "r14-07.local", "fingerprint": "ab" * 32,
                                        "room": "r14"})
        accounts = self.server.accounts
        accounts.sessions["x"] = {"account": "a", "device": device, "state": "active",
                                  "expires": "2999-01-01T00:00:00+00:00"}
        accounts.sessions["y"] = dict(accounts.sessions["x"], device="another")
        self.assertEqual([ask("POST", "/v1/report", {"name": "r14-07"}), ask("GET", "/v1/settings"),
                          ask("GET", "/v1/caches")], [200, 200, 200])
        with open(gs.DEVICES, "rb") as f:
            old_backup = json.load(f)

        class Service:
            @staticmethod
            def ask(request):
                try:
                    return accounts.admin(request)
                except admin.ga.AccountError as error:
                    return {"error": str(error)}
        listed = [d for d in admin.devices()["devices"] if d["id"] == device]
        self.assertEqual([(d["name"], d["self"]) for d in listed], [("r14-07", False)])
        self.assertFalse(admin.rekey.state()["active"])
        self.assertIn("error", admin.remove_device({"id": "unknown", "lost": True}, Service))
        self.assertFalse(admin.rekey.state()["active"])
        with mock.patch.object(admin.ga, "audit") as audit:
            self.assertEqual(admin.remove_device({"id": device, "lost": True}, Service), {"ok": True, "name": "r14-07"})
        audit.assert_called_once()
        self.assertEqual([ask("POST", "/v1/report", {"name": "r14-07"}), ask("GET", "/v1/settings"),
                          ask("GET", "/v1/caches"), ask("POST", "/v1/account/signin", {})], [401] * 4)
        self.assertNotIn(device, self.devices())
        self.assertEqual(server_mod.gc.announced_caches(), {})
        self.assertEqual(list(accounts.sessions), ["y"])
        accounts.sessions.clear()
        # An older backup does not bring its access back; a new pairing counts.
        self.assertNotIn(device, admin.rekey.without_removed(old_backup))
        self.assertIn(device, admin.rekey.without_removed({device: {"paired": "2999-01-01T00:00:00+00:00"}}))

        # The steps: the secrets there are, done once this server has another one.
        def done():
            return {s["id"]: s["done"] for s in admin.rekey.state()["steps"]}
        self.assertEqual(admin.rekey.state()["devices"], ["r14-07"])
        nothing = {"pairing": False, "main": False, "admin": False, "wifi": False}   # no classroom.json here
        self.assertEqual(done(), nothing)
        wifi("neues-wlan")
        self.assertEqual(done(), dict(nothing, wifi=True))
        hashes = gs.admin_hashes()
        with mock.patch.object(gs, "admin_hashes", return_value=dict(hashes, root_hash="$6$another")):
            self.assertEqual(done(), dict(nothing, wifi=True, main=True))
        # The school key: another key is new, the same one encrypted is not.
        with open(self.tmp + "/rekey-alt") as f:
            usable = {"version": 1, "private_key": f.read()}
        public = {}
        for name in ("alt", "neu"):
            with open(f"{self.tmp}/rekey-{name}.pub") as f:
                public[name] = {"version": 1, "school_public_key": f.read().strip()}
        seen = []
        for data in (usable, public["alt"], public["neu"]):
            with mock.patch.object(gs, "school_settings", return_value=({"classroom": data}, None)):
                seen.append(admin.rekey.secrets_now()["classroom"])
        self.assertEqual(seen[0], seen[1])
        self.assertNotEqual(seen[0], seen[2])
        path = os.path.join(side, "server.json")
        with open(path) as f:
            saved = f.read()
        config.write_file(path, dict(json.loads(saved), key=base64.b64encode(os.urandom(32)).decode()), 0o600)
        try:
            self.assertEqual(done(), dict(nothing, pairing=True, wifi=True))
        finally:
            with open(path, "w") as f:
                f.write(saved)
        with open(admin.rekey.REMOVED) as f:
            stored = f.read()
        for secret in (KEY, "altes-wlan", "neues-wlan", "$6$"):
            self.assertNotIn(secret, stored)
        self.assertEqual(os.stat(admin.rekey.REMOVED).st_mode & 0o777, 0o600)
        admin.rekey.finish()
        self.assertFalse(admin.rekey.state()["active"])
        self.assertNotIn(device, admin.rekey.without_removed(old_backup))

    def test_7c_connections(self):
        """Who opens many connections and says nothing takes neither the places of others nor all of the server's."""
        def hold(count, port):
            sockets = [socket.create_connection(("127.0.0.1", port), 5) for _ in range(count)]
            self.addCleanup(lambda: [s.close() for s in sockets])
            time.sleep(0.3)
            kept = 0
            for s in sockets:
                s.settimeout(0.01)
                try:
                    kept += s.recv(1) != b""
                except TimeoutError:
                    kept += 1
                except OSError:
                    pass
            return kept, sockets

        def free(server):
            for _ in range(100):
                if not server.places:
                    return True
                time.sleep(0.05)
            return False
        self.assertTrue(free(self.server))
        kept, sockets = hold(server_mod.MAX_CONNECTIONS_PER_ADDRESS + 40, gs.PORT)
        self.assertEqual(kept, server_mod.MAX_CONNECTIONS_PER_ADDRESS)
        real = server_mod.Server.process_request

        def elsewhere(server, request, client):     # everybody comes from 127.0.0.1 here
            real(server, request, ("192.0.2.9", client[1]))
        with mock.patch.object(server_mod.Server, "process_request", elsewhere):
            self.assertTrue(gs.fetch_certificate("127.0.0.1", timeout=5))
        for s in sockets:
            s.close()
        self.assertTrue(free(self.server), self.server.places)
        # All together: from many addresses, up to MAX_CONNECTIONS.
        number = iter(range(10000))
        with mock.patch.object(server_mod.Server, "process_request",
                               lambda server, request, client: real(server, request, (str(next(number)), client[1]))), \
                mock.patch.object(server_mod, "MAX_CONNECTIONS", 60):
            kept, sockets = hold(100, gs.PORT)
            self.assertEqual(kept, 60)
            for s in sockets:
                s.close()
            self.assertTrue(free(self.server))
        with mock.patch.object(server_mod.threading.Thread, "start", side_effect=RuntimeError("can't start new thread")):
            self.assertEqual(hold(1, gs.PORT)[0], 0)
        self.assertTrue(free(self.server))
        self.assertTrue(gs.fetch_certificate("127.0.0.1", timeout=5))

    def test_14_the_server_stays(self):
        self.assertIsNone(self.server.devices.remove(gs.device_id()))


if __name__ == "__main__":
    unittest.main()
