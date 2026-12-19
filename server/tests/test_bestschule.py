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
        self.assertEqual(result["counts"], {"pupils": 9, "teachers": 3, "classes": 3, "groups": 7})
        # Every page of the pupils (4 per page in the stand-in).
        for page in (1, 2, 3):
            self.assertIn(f"/api/students?include=groups&page={page} 200", self.log())
        # Only id, names and groups survive.
        text = json.dumps(result, ensure_ascii=False)
        for marker in ("+49 170 5550", "Nachteilsausgleich", "birthday", "2014-05", "Klassenlehrer"):
            self.assertNotIn(marker, text)
        ids = {g["name"]: g["external_id"] for g in result["groups"]}
        paul = next(r for r in result["rows"] if r["external_id"] == "student:101")
        self.assertEqual((sorted(paul["group_ids"]), paul["role"]),
                         (sorted([ids["5a"], ids["5EN1"], ids["Chor"]]), "pupil"))
        kuehn = next(r for r in result["rows"] if r["external_id"] == "teacher:9001")
        self.assertEqual(sorted(kuehn["group_ids"]), sorted([ids["5a"], ids["5EN1"], ids["Chor"]]))

        store_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, store_dir)
        with mock.patch.object(ga, "WORDS", WORDS):
            store = ga.Store(store_dir + "/accounts.json", store_dir + "/data")
            folders = store_dir + "/data/gruppen"

            def load(scenario=None):
                if scenario is not None:
                    self.scenario(scenario)
                    sign_in = self.run_sign_in()
                    self.assertEqual(sign_in.state, "done", sign_in.error)
                    return ga.check_rows(sign_in.result["rows"], sign_in.result["groups"])
                return ga.check_rows(result["rows"], result["groups"])
            # A group made by hand before the first import is taken by its exact name and gets the id.
            by_hand = store.new_group("Chor")
            rows, groups = load()
            preview = store.preview(rows, "beste.schule", groups)
            self.assertEqual((len(preview["new"]), len(preview["changed"]), len(preview["missing"])), (12, 0, 0))
            self.assertEqual(len(preview["new_groups"]), 9)
            self.assertEqual(preview["folders"], [{"name": "11BIO1", "dir": "11BIO1_"}, {"name": "chor", "dir": "chor_"}])
            store.apply_import(rows, "keep", "beste.schule", groups)
            store.ensure_folders()
            kinds = {g["name"]: g["kind"] for g in store.data["groups"]}
            self.assertEqual(kinds, {"5a": "class", "5b": "class", "6a": "class", "5EN1": "group", "6LA": "group",
                                     "Chor": "group", "Schülerzeitung": "group", "11bio1": "group",
                                     "11BIO1": "group", "chor": "group"})
            self.assertEqual((by_hand["external_id"], by_hand["source"]), (ids["Chor"], "beste.schule"))
            # Names that differ by case only: two groups, folders unique ignoring case. The folder that
            # was there keeps its name (Chor); of two new ones the lower-case one does (11bio1).
            dirs = {g["name"]: g["dir"] for g in store.data["groups"]}
            self.assertEqual((dirs["Chor"], dirs["chor"], dirs["11bio1"], dirs["11BIO1"]),
                             ("Chor", "chor_", "11bio1", "11BIO1_"))
            self.assertEqual(len({g["share"] for g in store.data["groups"]}), 10)
            self.assertTrue(os.path.isdir(folders + "/chor_") and os.path.isdir(folders + "/Chor"))
            again = store.preview(rows, "beste.schule", groups)
            self.assertEqual((again["new"], again["changed"], again["new_groups"], again["changed_groups"],
                              again["missing_groups"]), ([], [], [], [], []))
            mats = store.by_username("mats.claasen")
            self.assertEqual((mats["external_id"], mats["source"]), ("student:103", "beste.schule"))

            # The same year: 5b renamed to 5c (same id), Noah left, Lina renamed.
            with open(folders + "/5b/heft.txt", "w") as f:
                f.write("x")
            rows, groups = load({"changed": True})
            preview = store.preview(rows, "beste.schule", groups)
            self.assertEqual(preview["new"], [])
            self.assertEqual(preview["new_groups"], [])
            self.assertEqual([m["username"] for m in preview["missing"]], ["noah.gans"])
            self.assertEqual([c["username"] for c in preview["changed"]], ["lina.becker"])
            self.assertEqual([(c["name"], c["changes"]) for c in preview["changed_groups"]], [("5c", ["Name 5b → 5c"])])
            store.apply_import(rows, "lock", "beste.schule", groups)
            self.assertEqual(store.by_username("lina.becker")["last_name"], "Becker-Ross")      # the username stays
            self.assertTrue(store.by_username("noah.gans")["locked"])
            renamed = store.group_by_name("5c")
            self.assertEqual((renamed["kind"], renamed["dir"], renamed["external_id"]), ("class", "5c", ids["5b"]))
            self.assertIsNone(store.group_by_name("5b"))
            self.assertTrue(os.path.isfile(folders + "/5c/heft.txt"))
            self.assertIn(renamed["id"], store.by_username("mats.claasen")["groups"])

            # A new school year: every group has a new id (and the class is 5b again). An old group
            # whose name a new one has is proposed for deletion; 5a is kept all the same.
            with open(folders + "/5a/alt.txt", "w") as f:
                f.write("x")
            rows, groups = load({"year": 2})
            preview = store.preview(rows, "beste.schule", groups)
            self.assertEqual(len(preview["new_groups"]), 10)
            self.assertEqual(len(preview["missing_groups"]), 10)
            old = {m["name"]: m for m in preview["missing_groups"]}
            self.assertEqual(sorted(n for n, m in old.items() if not m.get("replaced")), ["5c"])
            self.assertEqual((old["5a"]["kept_name"], old["5a"]["kept_dir"]), ("5a alt", "5a alt"))
            self.assertNotIn("kept_name", old["5c"])        # no group of the new year has that name
            self.assertEqual(store.preview(rows, "beste.schule", groups, old_word="old")["missing_groups"][0]["kept_name"][-4:], " old")
            old_5a = store.group_by_name("5a")["id"]
            result2 = store.apply_import(rows, "keep", "beste.schule", groups,
                                         [m["id"] for m in preview["missing_groups"] if m.get("replaced") and m["name"] != "5a"])
            store.ensure_folders()
            self.assertEqual(len(result2["deleted_groups"]), 8)
            names = sorted(g["name"] for g in store.data["groups"])
            self.assertEqual(names, sorted(["5a alt", "5c"] + [g["name"] for g in groups]))
            kept = store.group(old_5a)
            self.assertEqual((kept["name"], kept["dir"]), ("5a alt", "5a alt"))
            self.assertTrue(os.path.isfile(folders + "/5a alt/alt.txt"))
            self.assertEqual(store.group_by_name("5a")["dir"], "5a")
            self.assertEqual(os.listdir(folders + "/5a"), [])
            # The deleted groups' folders left the shares; their names are free again. Chor and chor
            # arrive together now: the lower-case one keeps the plain name.
            self.assertEqual((store.group_by_name("chor")["dir"], store.group_by_name("Chor")["dir"]), ("chor", "Chor_"))
            self.assertEqual(store.group_by_name("5b")["dir"], "5b")
            self.assertEqual(len(os.listdir(store_dir + "/data/" + ga.TRASH)), 8)
            self.assertEqual(store.purge(days=-1), [])
            self.assertEqual(os.listdir(store_dir + "/data/" + ga.TRASH), [])
            # Kept once more beside a new 5a: "5a alt" is taken, so a number follows.
            rows, groups = load({"year": 3})
            again = {m["name"]: m for m in store.preview(rows, "beste.schule", groups)["missing_groups"]}
            self.assertEqual(again["5a"]["kept_name"], "5a alt 2")
            self.assertFalse(again["5a alt"].get("replaced"))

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
            ga.check_rows([], [{"external_id": "1", "name": "a", "kind": "folder"}])
        with self.assertRaises(ga.AccountError):
            ga.check_rows([{"external_id": "x", "first_name": "A", "last_name": "B", "role": "pupil",
                            "group_ids": ["2"]}], [{"external_id": "1", "name": "a", "kind": "group"}])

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
