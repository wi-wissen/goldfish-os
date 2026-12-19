#!/usr/bin/python3
"""Unit tests of the import from beste.schule (server/goldfish_bestschule.py)
against the stand-in server of the VM test
(.github/test-vm/beste-schule-standin.py), over HTTPS with a throw-away
certificate (trusted through SSL_CERT_FILE), without a VM:

    python3 -m unittest server/tests/test_bestschule.py

The sign-in with PKCE and the loopback answer, every page of the pupils,
an expired token, a refused refresh, a user who does not see the whole
school, a wrong client id, the dropped sensitive fields, and the preview
and import through goldfish_accounts (a renamed class, a pupil who left).
Needs openssl.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(REPO, "server"), os.path.join(REPO, "system", "usr", "lib", "goldfish")]
import goldfish_accounts as ga  # noqa: E402
import goldfish_bestschule as bs  # noqa: E402

STANDIN = os.path.join(REPO, ".github", "test-vm", "beste-schule-standin.py")
WORDS = os.path.join(REPO, "server", "words", "nouns-de.txt")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class StandIn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cert, key = cls.dir + "/cert.pem", cls.dir + "/key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                        "-nodes", "-days", "1", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                        "-keyout", key, "-out", cert], check=True, capture_output=True)
        cls.port = 18443 + os.getpid() % 1000
        cls.server = subprocess.Popen([sys.executable, STANDIN, str(cls.port), cert, key, cls.dir],
                                      stdout=subprocess.PIPE, text=True)
        cls.server.stdout.readline()
        cls.env = mock.patch.dict(os.environ, {"SSL_CERT_FILE": cert})
        cls.env.start()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.server.terminate()
        cls.server.wait()
        shutil.rmtree(cls.dir)

    def setUp(self):
        self.scenario({})
        self.url_file = self.dir + "/url"
        with open(self.url_file, "w") as f:
            f.write(f"https://localhost:{self.port}\n")
        patch = mock.patch.object(bs, "URL_OVERRIDE", self.url_file)
        patch.start()
        self.addCleanup(patch.stop)
        open(self.dir + "/requests.log", "w").close()

    def scenario(self, data):
        with open(self.dir + "/scenario.json", "w") as f:
            json.dump(dict({"clients": ["4711"]}, **data), f)

    def log(self):
        with open(self.dir + "/requests.log") as f:
            return f.read()

    def run_sign_in(self, client="4711"):
        """Plays the browser: the authorize address, then its redirect to
        the loopback address. Returns the finished SignIn."""
        sign_in = bs.SignIn(client)
        uri = sign_in.start()
        self.assertTrue(uri.startswith(f"https://localhost:{self.port}/oauth/authorize?"))
        self.assertIn("code_challenge_method=S256", uri)
        self.assertIn("scope=api%3Aread", uri)
        opener = urllib.request.build_opener(NoRedirect)
        try:
            opener.open(uri, timeout=10)
            location = None
        except urllib.error.HTTPError as answer:
            location = answer.headers.get("Location") if answer.code == 302 else None
        if location:
            self.assertRegex(location, r"^http://127\.0\.0\.1:[0-9]+/callback\?code=")
            urllib.request.urlopen(location, timeout=10).read()
        else:
            sign_in.cancel()
        for _ in range(100):
            if sign_in.state not in ("waiting", "loading"):
                break
            time.sleep(0.1)
        return sign_in

    def test_full_import_and_next_year(self):
        sign_in = self.run_sign_in()
        self.assertEqual(sign_in.state, "done", sign_in.error)
        result = sign_in.result
        self.assertEqual(result["school"], "Demoschule am Teich")
        self.assertEqual(result["counts"], {"pupils": 9, "teachers": 3, "classes": 3, "groups": 6})
        # Every page of the pupils (4 per page in the stand-in).
        for page in (1, 2, 3):
            self.assertIn(f"/api/students?include=groups&page={page} 200", self.log())
        # Only id, names and groups survive.
        text = json.dumps(result, ensure_ascii=False)
        for marker in ("+49 170 5550", "Nachteilsausgleich", "birthday", "2014-05", "Klassenlehrer"):
            self.assertNotIn(marker, text)
        paul = next(r for r in result["rows"] if r["external_id"] == "student:101")
        self.assertEqual((paul["class"], paul["groups"], paul["role"]), ("5a", ["5EN1", "Chor"], "pupil"))
        kuehn = next(r for r in result["rows"] if r["external_id"] == "teacher:9001")
        self.assertEqual((kuehn["role"], kuehn["groups"], kuehn["classes"]), ("teacher", ["5a", "5EN1", "Chor"], ["5a"]))
        lea = next(r for r in result["rows"] if r["external_id"] == "student:108")
        self.assertEqual(lea["class"], "")

        # The same preview and import as a CSV file.
        store_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, store_dir)
        with mock.patch.object(ga, "WORDS", WORDS), mock.patch.object(ga.Store, "ensure_folders", lambda s: None):
            store = ga.Store(store_dir + "/accounts.json", store_dir + "/data")
            rows, groups = ga.check_rows(result["rows"], [list(g) for g in result["groups"]])
            preview = store.preview(rows, "beste.schule", groups)
            self.assertEqual((len(preview["new"]), len(preview["changed"]), len(preview["missing"])), (12, 0, 0))
            store.apply_import(rows, "keep", "beste.schule", groups)
            kinds = {g["name"]: g["kind"] for g in store.data["groups"]}
            self.assertEqual(kinds, {"5a": "class", "5b": "class", "6a": "class", "5EN1": "group", "6LA": "group",
                                     "Chor": "group", "Schülerzeitung": "group", "11bio1": "group",
                                     "11BIO1": "group"})
            # Two courses whose names differ by case only stay two groups with two shares.
            self.assertNotEqual(store.group_by_name("11bio1", True)["share"], store.group_by_name("11BIO1", True)["share"])
            self.assertEqual(store.preview(rows, "beste.schule", groups)["changed"], [])
            mats = store.by_username("mats.claasen")
            self.assertEqual((mats["external_id"], mats["source"]), ("student:103", "beste.schule"))

            # Next school year: new group ids, 5b renamed to 5c, Noah left, Lina renamed.
            self.scenario({"year": 2})
            sign_in = self.run_sign_in()
            self.assertEqual(sign_in.state, "done", sign_in.error)
            rows, groups = ga.check_rows(sign_in.result["rows"], [list(g) for g in sign_in.result["groups"]])
            preview = store.preview(rows, "beste.schule", groups)
            self.assertEqual(preview["new"], [])
            self.assertEqual([m["username"] for m in preview["missing"]], ["noah.gans"])
            changed = {c["username"]: c["changes"] for c in preview["changed"]}
            self.assertEqual(sorted(changed), ["ella.dorn", "lina.becker", "mats.claasen", "tim.ilse",
                                               "tobias.brandt"])
            self.assertIn("Gruppen 5b → 5c", changed["mats.claasen"])
            self.assertEqual(preview["new_groups"], ["5c"])
            store.apply_import(rows, "lock", "beste.schule", groups)
            lina = store.by_username("lina.becker")
            self.assertEqual(lina["last_name"], "Becker-Ross")      # the username stays
            self.assertTrue(store.by_username("noah.gans")["locked"])
            self.assertEqual(sum(1 for g in store.data["groups"] if g["name"] == "5a"), 1)
            self.assertEqual(store.group_by_name("5c")["kind"], "class")

    def test_expired_token_is_refreshed_once(self):
        self.scenario({"expire_after": 3})
        sign_in = self.run_sign_in()
        self.assertEqual(sign_in.state, "done", sign_in.error)
        self.assertGreaterEqual(sign_in.refreshed, 1)
        self.assertIn("refresh_token 200", self.log())
        self.assertEqual(sign_in.result["counts"]["pupils"], 9)

    def test_refused_refresh(self):
        self.scenario({"expire_after": 3, "refresh": False})
        sign_in = self.run_sign_in()
        self.assertEqual((sign_in.state, sign_in.error), ("error", "Die Anmeldung bei beste.schule ist abgelaufen."))

    def test_user_who_does_not_see_everything(self):
        self.scenario({"role": "teacher"})
        sign_in = self.run_sign_in()
        self.assertEqual(sign_in.state, "error")
        self.assertIn("sieht nicht alle Klassen", sign_in.error)
        self.assertNotIn("/api/students", self.log())

    def test_wrong_client(self):
        sign_in = self.run_sign_in("999")
        self.assertEqual(sign_in.state, "error")
        self.assertIn("401 invalid_client", self.log())

    def test_wrong_state_is_ignored(self):
        sign_in = bs.SignIn("4711")
        sign_in.start()
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(sign_in.redirect + "?code=x&state=wrong", timeout=10)
        self.assertEqual(sign_in.state, "waiting")
        sign_in.cancel()

    def test_http_is_refused(self):
        with open(self.url_file, "w") as f:
            f.write("http://localhost:1\n")
        with self.assertRaises(bs.SourceError):
            bs.SignIn("4711")


class Rows(unittest.TestCase):
    def test_check_rows(self):
        with self.assertRaises(ga.AccountError):
            ga.check_rows([{"external_id": "x", "first_name": "A", "last_name": "B", "role": "root"}])
        with self.assertRaises(ga.AccountError):
            ga.check_rows([{"external_id": "x", "first_name": "A\n", "last_name": "B", "role": "pupil"}])
        with self.assertRaises(ga.AccountError):
            ga.check_rows([], [["a", "folder"]])

    def test_client_id(self):
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory)
        env = directory + "/school.env"
        with open(env, "w") as f:
            f.write("BESTE_SCHULE_CLIENT_ID=\n")
        with mock.patch.object(bs, "SCHOOL_ENV", env), mock.patch.object(bs, "SETTINGS", directory + "/s.json"):
            self.assertEqual(bs.client_id(), ("", False))
            bs.save_client_id("271")
            self.assertEqual(bs.client_id(), ("271", False))
            self.assertEqual(os.stat(directory + "/s.json").st_mode & 0o777, 0o600)
            with open(env, "w") as f:
                f.write('BESTE_SCHULE_CLIENT_ID="12"\n')
            self.assertEqual(bs.client_id(), ("12", True))
            with self.assertRaises(bs.SourceError):
                bs.save_client_id("1 2")


if __name__ == "__main__":
    unittest.main()
