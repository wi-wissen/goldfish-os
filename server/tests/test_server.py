#!/usr/bin/python3
"""Unit tests of the school server's service and protocol, without a VM:
the service (server/goldfish-server) runs in this process on port 47110 of
localhost with a temporary state directory, a fake /etc/shadow and a fake
mDNS; the device side (server/goldfish-server-client) talks to it.

    python3 -m unittest server/tests/test_server.py      (or pytest)

Checks: roles from device.json and server.json; pairing with the admin
password (a wrong password pairs nothing, rate limit), pairing with the
school's key in both directions (a wrong key, a server without the key and
two servers with the key pair nothing), reports with last seen, no report
to a server with another certificate, the code and the CSV columns. The VM
test does the rest (.github/test-vm/server-test.sh).
"""

import base64
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(REPO, "server"), os.path.join(REPO, "system/usr/lib/goldfish")]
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
                   "PAIRED_CERT": cls.tmp + "/client/server.crt", "STATUS": cls.tmp + "/server-status.json"}
        for name, value in patches.items():
            setattr(gs, name, value)
        hashed = subprocess.run(["openssl", "passwd", "-6", PASSWORD], capture_output=True, text=True,
                                check=True).stdout.strip()
        shadow = os.path.join(cls.tmp, "shadow")
        with open(shadow, "w") as f:
            f.write(f"root:!:1::::::\nadmin:{hashed}:1:0:99999:7:::\n")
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
        with mock.patch.object(server_mod.signal, "signal"):
            threading.Thread(target=server_mod.serve, daemon=True).start()
            for _ in range(100):
                try:
                    gs.fetch_certificate("127.0.0.1", timeout=1)
                    break
                except gs.ServerError:
                    time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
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

    def test_3_password(self):
        self.forget()
        with self.client():
            with self.assertRaises(gs.ServerError) as wrong:
                client_mod.pair("127.0.0.1", self.fingerprint(), "falsch")
            self.assertIn("Falsches Admin-Passwort", wrong.exception.german)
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


if __name__ == "__main__":
    unittest.main()
