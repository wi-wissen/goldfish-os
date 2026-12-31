#!/usr/bin/python3
"""Unit tests of the accounts of the school server (server/goldfish_accounts.py,
server/goldfish_server_accounts.py), without a VM and without Samba:
usernames, first passwords and the forced change, the lock after wrong
attempts, the teacher mode's limits, the CSV import with its preview, the
password list, the sambacc configuration and the folders.

    python3 -m unittest server/tests/test_accounts.py

Needs libxcrypt and openssl (with the legacy provider for MD4). The VM test
does the rest (.github/test-vm/server-accounts-test.sh).
"""

import csv
import io
import json
import os
import shutil
import socket
import stat
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(REPO, "server")]
import goldfish_accounts as ga  # noqa: E402
import goldfish_server_accounts as gsa  # noqa: E402

REAL_SLEEP = time.sleep
WORDS = os.path.join(REPO, "server", "words", "nouns-de.txt")


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        patches = [mock.patch.object(ga, "WORDS", WORDS), mock.patch.object(ga, "AUDIT_LOG", self.dir + "/audit.log"),
                   mock.patch.object(ga, "USAGE", self.dir + "/usage.json"),
                   mock.patch.object(ga.Store, "ensure_folders", lambda s: None),
                   mock.patch.object(gsa.time, "sleep", lambda s: None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.service = gsa.AccountService(self.dir + "/accounts.json", self.dir + "/data",
                                          self.dir + "/sessions.json", samba=False)
        self.store = self.service.store


class Usernames(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(ga.name_part("  Jürgen-Maß  "), "juergen-mass")
        self.assertEqual(ga.name_part("Zoë D'Arcy"), "zoe-d-arcy")
        self.assertEqual(ga.name_part("Ana  María"), "ana-maria")
        self.assertEqual(ga.build_username("{vorname}.{nachname}", "Anna", "Schmidt", set()), "anna.schmidt")
        taken = {"anna.schmidt"}
        self.assertEqual(ga.build_username("{vorname}.{nachname}", "Anna", "Schmidt", taken), "anna.schmidt2")
        taken.add("anna.schmidt2")
        self.assertEqual(ga.build_username("{vorname}.{nachname}", "Anna", "Schmidt", taken), "anna.schmidt3")
        self.assertEqual(ga.build_username("{v}{nachname}", "Örs", "Ünal", set()), "ouenal")

    def test_pattern(self):
        ga.check_pattern("{v}.{nachname}")
        for bad in ("", "{name}", "abc", "{vorname} {nachname}"):
            with self.assertRaises(ga.AccountError):
                ga.check_pattern(bad)

    def test_word_list(self):
        with open(WORDS, encoding="utf-8") as f:
            words = [w.strip() for w in f if w.strip()]
        self.assertGreater(len(words), 1000)
        self.assertEqual(len(words), len(set(words)))
        for word in words:
            self.assertRegex(word, r"^[A-Z][a-z]{3,7}$")

    def test_nt_hash(self):
        # The well-known NT hash of "password".
        self.assertEqual(ga.nt_hash("password"), "8846F7EAEE8FB117AD06BDD830B7586C")


class SignIn(Base):
    def setUp(self):
        super().setUp()
        self.class7a = self.store.new_group("7a", "class")
        self.pupil = self.store.new_account("Paula", "Beispiel", "pupil", [self.class7a["id"]])
        self.teacher = self.store.new_account("Konrad", "Beispiel", "teacher", [self.class7a["id"]])
        self.store.save()

    def call(self, path, device="dev1", **data):
        return self.service.handle(path, data, device, "r12-02")

    def first_sign_in(self, account, new="geheim-123"):
        status, answer = self.call("/v1/account/signin", username=account["username"],
                                   password=account["first_password"])
        self.assertEqual((status, answer["state"]), (200, "change"))
        self.assertNotIn("drives", answer)
        status, answer = self.call("/v1/account/password", session=answer["session"], new_password=new)
        self.assertEqual(status, 200)
        return answer

    def test_first_password_once_and_change(self):
        first = self.pupil["first_password"]
        status, answer = self.call("/v1/account/signin", username="paula.beispiel", password=first)
        self.assertEqual((status, answer["state"]), (200, "change"))
        self.assertEqual(self.store.samba_users(), [])
        status, _ = self.call("/v1/account/drives", session=answer["session"])
        self.assertEqual(status, 403)          # nothing before the own password
        status, weak = self.call("/v1/account/password", session=answer["session"], new_password="kurz")
        self.assertEqual(status, 400)
        status, done = self.call("/v1/account/password", session=answer["session"], new_password="geheim-123")
        self.assertEqual(status, 200)
        self.assertEqual([d["share"] for d in done["drives"]], ["paula.beispiel", "7a", "schule"])
        self.assertEqual([d["name"] for d in done["drives"]][0::2], ["Persönlicher Ordner", "Schule"])
        self.assertEqual([a["username"] for a in self.store.samba_users()], ["paula.beispiel"])
        status, _ = self.call("/v1/account/signin", username="paula.beispiel", password=first)
        self.assertEqual(status, 403)          # the first password does not work a second time
        status, answer = self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")
        self.assertEqual((status, answer["state"]), (200, "active"))
        stored = json.dumps(self.store.data)
        self.assertNotIn("geheim-123", stored)
        # Only this account: the other one may have drawn the same word.
        self.assertNotIn(first, json.dumps(self.pupil))

    def test_change_and_old_password(self):
        self.first_sign_in(self.pupil)
        _, answer = self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")
        status, _ = self.call("/v1/account/password", session=answer["session"], old_password="falsch-falsch",
                              new_password="anderes-456")
        self.assertEqual(status, 403)
        status, _ = self.call("/v1/account/password", session=answer["session"], old_password="geheim-123",
                              new_password="anderes-456")
        self.assertEqual(status, 200)
        self.assertEqual(self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")[0], 403)
        self.assertEqual(self.call("/v1/account/signin", username="paula.beispiel", password="anderes-456")[0], 200)

    def test_change_signs_the_others_out(self):
        self.first_sign_in(self.pupil)
        self.first_sign_in(self.teacher, "lehrer-789")
        teacher = self.call("/v1/account/signin", username="konrad.beispiel", password="lehrer-789")[1]
        mine, other = [self.call("/v1/account/signin", device=device, username="paula.beispiel",
                                  password="geheim-123")[1] for device in ("dev1", "dev2")]
        old = self.call("/v1/account/signin", device="dev1", username="paula.beispiel", password="geheim-123")[1]
        ended = []
        self.service.devices = mock.Mock(inventory=lambda device: {"dev1": {"ip_addresses": "10.0.0.7 fd00::7"}}[device])
        self.service.samba = mock.Mock(end_connections=lambda name, keep: ended.append((name, keep)))
        self.addCleanup(setattr, self.service, "samba", None)
        status, _ = self.service.handle("/v1/account/password", {"session": mine["session"], "old_password": "geheim-123",
                                                                 "new_password": "anderes-456"}, "dev1", "r1", "::ffff:10.0.0.8")
        self.assertEqual(status, 200)
        self.assertEqual(ended, [("paula.beispiel", {"10.0.0.8", "10.0.0.7", "fd00::7"})])
        self.assertEqual(self.call("/v1/account/drives", device="dev1", session=mine["session"])[0], 200)
        self.assertEqual(self.call("/v1/account/drives", device="dev2", session=other["session"])[0], 401)
        self.assertEqual(self.call("/v1/account/drives", device="dev1", session=old["session"])[0], 401)
        self.assertEqual(self.call("/v1/account/drives", session=teacher["session"])[0], 200)

    def test_lock_after_five(self):
        self.first_sign_in(self.pupil)
        for _ in range(4):
            self.assertEqual(self.call("/v1/account/signin", username="paula.beispiel", password="falsch")[0], 403)
        self.assertEqual(self.call("/v1/account/signin", username="paula.beispiel", password="falsch")[0], 423)
        status, answer = self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")
        self.assertEqual(status, 423)
        self.assertLessEqual(answer["seconds"], 300)
        with mock.patch.object(gsa.time, "monotonic", return_value=gsa.time.monotonic() + 301):
            self.assertEqual(self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")[0], 200)

    def lock(self, device):
        for _ in range(5):
            self.call("/v1/account/signin", device=device, username="paula.beispiel", password="falsch")

    def test_lock_only_on_that_device(self):
        self.first_sign_in(self.pupil)
        self.lock("dev1")
        self.assertEqual(self.call("/v1/account/signin", device="dev1", username="paula.beispiel",
                                   password="geheim-123")[0], 423)
        self.assertEqual(self.call("/v1/account/signin", device="dev2", username="paula.beispiel",
                                   password="geheim-123")[0], 200)
        # The wrong old password in a password change counts on the session's device too.
        _, answer = self.call("/v1/account/signin", device="dev2", username="paula.beispiel", password="geheim-123")
        for _ in range(5):
            self.call("/v1/account/password", device="dev2", session=answer["session"],
                      old_password="falsch-falsch", new_password="anderes-456")
        self.assertEqual(self.call("/v1/account/signin", device="dev2", username="paula.beispiel",
                                   password="geheim-123")[0], 423)
        self.assertEqual(self.call("/v1/account/signin", device="dev3", username="paula.beispiel",
                                   password="geheim-123")[0], 200)

    def test_success_clears_count_on_that_device(self):
        self.first_sign_in(self.pupil)
        for device in ("dev1", "dev2"):
            for _ in range(4):
                self.call("/v1/account/signin", device=device, username="paula.beispiel", password="falsch")
        self.assertEqual(self.call("/v1/account/signin", device="dev1", username="paula.beispiel",
                                   password="geheim-123")[0], 200)
        self.assertEqual(self.call("/v1/account/signin", device="dev1", username="paula.beispiel",
                                   password="falsch")[0], 403)
        self.assertEqual(self.call("/v1/account/signin", device="dev2", username="paula.beispiel",
                                   password="falsch")[0], 423)

    def test_reset_clears_lock_on_all_devices(self):
        self.first_sign_in(self.pupil)
        self.lock("dev1")
        self.lock("dev2")
        password = self.service.reset(self.pupil)
        self.assertEqual(self.service.failures, {})
        self.assertEqual(self.call("/v1/account/signin", device="dev1", username="paula.beispiel",
                                   password="falsch")[0], 403)      # counted afresh, not blocked
        status, answer = self.call("/v1/account/signin", device="dev2", username="paula.beispiel",
                                   password=password)
        self.assertEqual((status, answer["state"]), (200, "change"))

    def test_entries_expire(self):
        self.first_sign_in(self.pupil)
        self.lock("dev1")
        self.call("/v1/account/signin", device="dev2", username="paula.beispiel", password="falsch")
        self.assertEqual(len(self.service.failures), 2)
        later = gsa.time.monotonic() + 301
        with mock.patch.object(gsa.time, "monotonic", return_value=later):
            self.assertEqual(self.call("/v1/account/signin", device="dev1", username="paula.beispiel",
                                       password="geheim-123")[0], 200)
            self.call("/v1/account/signin", device="dev3", username="paula.beispiel", password="falsch")
        self.assertEqual(list(self.service.failures), [(self.pupil["id"], "dev3")])

    def test_device_limit_counts_unknown_names(self):
        self.first_sign_in(self.pupil)
        statuses = [self.call("/v1/account/signin", username=f"niemand{i}", password="x")[0] for i in range(25)]
        self.assertEqual(statuses, [403] * gsa.MAX_DEVICE_FAILURES + [423] * (25 - gsa.MAX_DEVICE_FAILURES))
        status, answer = self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")
        self.assertEqual(status, 423)
        self.assertLessEqual(answer["seconds"], 300)
        # Another device is not blocked, and this one no longer after five minutes.
        self.assertEqual(self.call("/v1/account/signin", device="dev2", username="paula.beispiel",
                                   password="geheim-123")[0], 200)
        with mock.patch.object(gsa.time, "monotonic", return_value=gsa.time.monotonic() + 301):
            self.assertEqual(self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")[0], 200)

    def test_device_limit_with_right_ones_between(self):
        self.first_sign_in(self.pupil)
        for i in range(gsa.MAX_DEVICE_FAILURES):
            self.assertEqual(self.call("/v1/account/signin", username=f"niemand{i}", password="x")[0], 403)
            if i % 5 == 0:
                self.assertEqual(self.call("/v1/account/signin", username="paula.beispiel",
                                           password="geheim-123")[0], 200)
        self.assertEqual(self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")[0], 423)

    def test_wrong_ones_hold_nobody_up(self):
        """A right sign-in while 30 wrong ones (unknown names and wrong passwords) wait their second."""
        self.first_sign_in(self.pupil)
        self.first_sign_in(self.teacher, "lehrer-pass")
        results, waited = [], []

        def wait(seconds):
            waited.append(seconds)
            REAL_SLEEP(seconds)

        def wrong(number):
            name = "konrad.beispiel" if number % 3 == 0 else f"niemand{number}"
            results.append(self.call("/v1/account/signin", device=f"dev{number}", username=name, password="falsch")[0])
        with mock.patch.object(gsa.time, "sleep", wait):
            threads = [threading.Thread(target=wrong, args=(i,)) for i in range(30)]
            begin = gsa.time.monotonic()
            for thread in threads:
                thread.start()
            status = self.call("/v1/account/signin", device="right", username="paula.beispiel",
                               password="geheim-123")[0]
            took = gsa.time.monotonic() - begin
            for thread in threads:
                thread.join()
        self.assertEqual(status, 200)
        self.assertLess(took, 2)
        self.assertEqual((results, waited), ([403] * 30, [1] * 30))

    def test_reset_expires_at_midnight(self):
        self.first_sign_in(self.pupil)
        password = self.service.reset(self.pupil)
        self.assertEqual(self.store.samba_users(), [])
        self.assertTrue(self.pupil["first_expires"])
        self.pupil["first_expires"] = "2000-01-01T00:00:00+00:00"
        self.assertEqual(self.call("/v1/account/signin", username="paula.beispiel", password=password)[0], 403)

    def test_teacher_mode(self):
        self.first_sign_in(self.teacher, "lehrer-pass")
        _, answer = self.call("/v1/account/signin", username="konrad.beispiel", password="lehrer-pass")
        session = answer["session"]
        status, pupils = self.call("/v1/teacher/pupils", session=session)
        self.assertEqual(status, 200)
        self.assertEqual([p["username"] for p in pupils["pupils"]], ["paula.beispiel"])
        self.assertEqual(set(pupils["pupils"][0]), {"id", "display_name", "username", "groups"})
        status, reset = self.call("/v1/teacher/reset", session=session, account=self.pupil["id"])
        self.assertEqual(status, 200)
        self.assertEqual(self.store.check_sign_in(self.pupil, reset["password"]), "first")
        self.assertEqual(self.call("/v1/teacher/reset", session=session, account=self.teacher["id"])[0], 403)
        for path in ("/v1/teacher/delete", "/v1/admin/accounts", "/v1/account/whatever"):
            self.assertEqual(self.call(path, session=session, account=self.pupil["id"])[0], 403, path)
        self.assertEqual(self.call("/v1/teacher/pupils", device="other", session=session)[0], 401)
        with open(ga.AUDIT_LOG, encoding="utf-8") as f:
            self.assertIn("password reset by konrad.beispiel (Lehrer:in, device r12-02) for paula.beispiel", f.read())

    def test_pupil_refused(self):
        self.first_sign_in(self.pupil)
        _, answer = self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")
        for path in ("/v1/teacher/pupils", "/v1/teacher/reset"):
            self.assertEqual(self.call(path, session=answer["session"], account=self.pupil["id"])[0], 403)

    def test_deleted_cannot_sign_in(self):
        self.first_sign_in(self.pupil)
        _, answer = self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")
        # With the admin password only those of Schüler:innen (goldfish-server-admin).
        teacher = self.store.new_account("Emil", "Lehrer", "teacher", [])
        self.assertTrue(self.service.admin({"command": "reset_password", "id": teacher["id"], "role": "pupil"})["main_password"])
        self.assertIn("password", self.service.admin({"command": "reset_password", "id": self.pupil["id"], "role": "pupil"}))
        self.service.admin({"command": "delete_account", "id": self.pupil["id"]})
        self.assertEqual(self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")[0], 403)
        self.assertEqual(self.call("/v1/account/drives", session=answer["session"])[0], 401)
        self.assertEqual(self.store.samba_users(), [])
        # The username stays taken while the files are kept.
        again = self.store.new_account("Paula", "Beispiel", "pupil")
        self.assertEqual(again["username"], "paula.beispiel2")


class NoAppearance(SignIn):
    """Darstellung is kept in a file on the person's own drive
    (goldfish_appearance.py), not by the server: no endpoint, no value."""

    def test_not_kept_by_the_server(self):
        self.first_sign_in(self.pupil, "geheim-123")
        status, answer = self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")
        self.assertEqual(status, 200)
        self.assertNotIn("appearance", answer)
        status, _ = self.call("/v1/account/appearance", session=answer["session"], appearance={"style": "dark"})
        self.assertNotEqual(status, 200)
        self.assertNotIn("appearance", self.pupil)


class Import(Base):
    CSV = "id;vorname;nachname;rolle;klasse;gruppen\n1;Anna;Schmidt;Schüler:in;7a;Chor\n" \
          "2;Anna;Schmidt;Schüler:in;7b;\n3;Lena;Muster;Lehrer:in;;Chor Mathe\n"

    def test_preview_then_apply(self):
        preview = self.service.admin({"command": "import_preview", "csv": self.CSV})["preview"]
        self.assertEqual([n["username"] for n in preview["new"]], ["anna.schmidt", "anna.schmidt2", "lena.muster"])
        self.assertEqual(self.store.accounts(), [])        # nothing changed yet
        self.service.admin({"command": "import_apply", "csv": self.CSV})
        self.assertEqual(len(self.store.accounts()), 3)
        changed = self.CSV.replace("1;Anna;Schmidt", "1;Anna;Neumann")
        preview = self.service.admin({"command": "import_preview", "csv": changed})["preview"]
        self.assertEqual((len(preview["new"]), len(preview["changed"])), (0, 1))
        self.service.admin({"command": "import_apply", "csv": changed})
        anna = next(a for a in self.store.accounts() if a["external_id"] == "1")
        self.assertEqual((anna["username"], anna["last_name"]), ("anna.schmidt", "Neumann"))
        missing = self.service.admin({"command": "import_preview", "csv": changed.split("3;Lena")[0]})["preview"]
        self.assertEqual([m["username"] for m in missing["missing"]], ["lena.muster"])

    def test_missing_locked_then_back(self):
        self.service.admin({"command": "import_apply", "csv": self.CSV})
        lena = self.store.by_username("lena.muster")
        self.store.set_password(lena, "geheim-2026")
        self.assertIn(lena, self.store.samba_users())
        short = self.CSV.split("3;Lena")[0]
        result = self.service.admin({"command": "import_apply", "csv": short, "missing": "lock"})["result"]
        self.assertEqual(result["locked"], ["lena.muster"])
        self.assertIsNone(self.store.check_sign_in(lena, "geheim-2026"))
        self.assertNotIn(lena, self.store.samba_users())
        self.assertEqual(len(self.store.accounts()), 3)            # kept, files too
        self.service.admin({"command": "import_apply", "csv": self.CSV})
        self.assertEqual(self.store.check_sign_in(lena, "geheim-2026"), "own")
        self.service.admin({"command": "update_account", "id": lena["id"], "locked": True})
        self.assertIsNone(self.store.check_sign_in(lena, "geheim-2026"))

    def test_password_list(self):
        self.service.admin({"command": "import_apply", "csv": self.CSV})
        rows = self.service.admin({"command": "password_list"})["rows"]
        self.assertEqual([(r["group"], r["username"]) for r in rows],
                         [("7a", "anna.schmidt"), ("7b", "anna.schmidt2"), ("Chor", "lena.muster")])
        self.assertTrue(all(r["password"] for r in rows))
        chor = self.store.group_by_name("Chor")
        rows = self.service.admin({"command": "password_list", "group": chor["id"]})["rows"]
        self.assertEqual(len(rows), 2)

    def test_export_without_formulas(self):
        """Nothing in the export begins like a formula, and reading it back gives the same accounts."""
        names = ["=1+1", "+49", "-Anna", "@home", "'=x", "''-y", "'t Hooft", "\uff1d1", "Anna-Lena", "'"]
        store = ga.Store(self.dir + "/csv.json", self.dir + "/csv")
        group = store.new_group("=cmd|' /C calc'!A0", "class")
        with mock.patch.object(ga, "first_password", return_value="Apfel"):
            for number, name in enumerate(names):
                store.new_account(name, "Beispiel", "pupil", [group["id"]], external_id=f"-{number}")
        for separator in ";,":
            text = store.export_csv(separator)
            for row in csv.reader(io.StringIO(text), delimiter=separator):
                for cell in row:
                    self.assertFalse(cell.lstrip().startswith(tuple("=+-@\uff1d")), cell)
            rows = ga.parse_csv(text)
            self.assertEqual(sorted(r["first_name"] for r in rows), sorted(names))
            self.assertEqual({r["class"] for r in rows}, {group["name"]})
            self.assertEqual({r["external_id"] for r in rows}, {f"-{n}" for n in range(len(names))})
            preview = store.preview(rows)
            self.assertEqual((preview["new"], preview["changed"], preview["missing"]), ([], [], []))

    def test_bad_csv(self):
        for text in ("vorname;nachname\nA;B\n", "vorname;nachname;rolle\nA;B;Hausmeister\n",
                     "id;vorname;nachname;rolle\n1;A;B;Admin\n1;C;D;Admin\n"):
            with self.assertRaises(ga.AccountError):
                ga.parse_csv(text)


class AdminSocket(Base):
    """The socket for the admin's commands is made while other threads of the server work."""

    def test_it_is_private_and_changes_nothing_for_the_other_threads(self):
        path, bound, go_on = self.dir + "/run/admin.sock", threading.Event(), threading.Event()

        class Slow(socket.socket):
            def bind(self, address):
                super().bind(address)
                bound.set()
                go_on.wait(10)

        self.addCleanup(go_on.set)
        self.addCleanup(os.umask, os.umask(0o022))
        with mock.patch.object(gsa, "ADMIN_SOCKET", path), mock.patch.object(gsa.socket, "socket", Slow):
            threading.Thread(target=self.service.serve_admin, daemon=True).start()
            self.assertTrue(bound.wait(10))
            os.makedirs(self.dir + "/cache", mode=0o755)  # as another thread does it just then
            self.assertEqual(stat.S_IMODE(os.stat(self.dir + "/cache").st_mode), 0o755)
            self.assertFalse(os.path.exists(path) and os.stat(path).st_mode & 0o077)
            go_on.set()
            for _ in range(1000):
                if os.path.exists(path) and os.listdir(self.dir + "/run") == ["admin.sock"]:
                    break
                threading.Event().wait(0.01)
        self.assertEqual(os.listdir(self.dir + "/run"), ["admin.sock"])
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.connect(path)


class SambaConfig(Base):
    def test_config(self):
        g = self.store.new_group("Chor")
        g["write"] = "teachers"
        pupil = self.store.new_account("Ali", "Beispiel", "pupil", [g["id"]])
        teacher = self.store.new_account("Lena", "Muster", "teacher", [g["id"]])
        self.store.set_password(pupil, "geheim-123")
        self.store.set_password(teacher, "geheim-456")
        config = self.store.samba_config()
        shares = config["shares"]
        self.assertEqual(shares["homes"]["options"]["valid users"], "%S")
        self.assertEqual(shares["chor"]["options"]["write list"], "@gf-lehrer")
        self.assertEqual(shares["chor"]["options"]["read only"], "yes")
        self.assertEqual(shares["schule"]["options"]["valid users"], "@gf-alle")
        groups = {g["name"]: g.get("members") for g in config["groups"]["all_entries"]}
        self.assertEqual(groups["gf-lehrer"], ["lena.muster"])
        self.assertEqual(groups["gf-chor"], ["ali.beispiel", "lena.muster"])
        self.assertTrue(all(s["permissions"] == {"method": "none"} for s in shares.values()))
        self.assertNotIn("password", json.dumps(config["users"]))
        # What it does with a real smbd: test_samba.py.
        options = config["globals"]["goldfish"]["options"]
        self.assertEqual(options["restrict anonymous"], "2")
        self.assertEqual([options[k] for k in ("server min protocol", "server smb encrypt", "server signing")],
                         ["SMB3_11", "required", "mandatory"])
        full = self.store.samba_config(read_only=True)["shares"]
        self.assertTrue(all(s["options"]["read only"] == "yes" and "write list" not in s["options"]
                            for s in full.values()))


class CheckStore(Base):
    """The accounts of a backup are checked like new input before a restore."""

    def setUp(self):
        super().setUp()
        group = self.store.new_group("7a", "class")
        self.pupil = self.store.new_account("Paula", "Beispiel", "pupil", [group["id"]])
        self.store.new_account("Konrad", "Beispiel", "teacher", [group["id"]])

    def test_what_the_system_writes(self):
        self.store.set_password(self.store.new_account("Eigenes", "Passwort", "pupil"), "geheim-123")
        with mock.patch.object(ga, "first_password", return_value="Apfel"):
            for name in ("Chor", "chor", "AG: Schach/Go", "Über-Mittag", ".versteckt", "5a alt 2"):
                self.store.new_group(name)
            for first, last in (("Ærø", "Ω"), ("Anna", "Beispiel"), ("Anna", "Beispiel"), ("X" * 100, "Y" * 100), ("", "schule")):
                account = self.store.new_account(first, last, "pupil")
            self.store.delete_account(account)
            self.store.delete_group(self.store.group_by_name("Chor"))
            self.store.reset_password(self.pupil)
        ga.check_store(json.loads(json.dumps(self.store.data)))
        ga.check_store(ga.empty_store())
        old = json.loads(json.dumps(self.store.data))     # before groups had a folder name of their own
        for group in old["groups"]:
            del group["dir"]
        del old["deleted_groups"]
        ga.check_store(old)

    def test_refused(self):
        self.store.delete_group(self.store.new_group("weg"))
        good = json.dumps(self.store.data)
        paths = ("..", "../x", "/etc", "a/b", ".", "", "a\nb", "a\0b", None, 7, ["x"])
        wrong = [("accounts", "username", v) for v in (*paths, "schule", "root", "Anna", "a b", "%S", "7a", "konrad.beispiel", "a" * 63)]
        wrong += [("accounts", "id", v) for v in paths]
        wrong += [("accounts", "uid", v) for v in (0, 1000, -1, True, "200000", None, 2 ** 40)]
        wrong += [("accounts", "role", "root"), ("accounts", "first_name", "a\nb"), ("accounts", "nt_hash", "x"),
                  ("accounts", "password_hash", "$y$a:b"), ("accounts", "groups", "7a"), ("accounts", "deleted", "gestern")]
        wrong += [("groups", "dir", v) for v in paths if v not in (None, "")] + [("groups", "dir", " a"), ("groups", "dir", "a.")]
        wrong += [("groups", "share", v) for v in (*paths, "schule", "global", "homes", "a]", "paula.beispiel")]
        wrong += [("groups", "id", v) for v in paths] + [("groups", "name", v) for v in ("", "a\nb", None, "x" * 101)]
        wrong += [("groups", "gid", v) for v in (0, 1000, 300000, 300001, None)]
        wrong += [("groups", "write", "everybody"), ("groups", "kind", "x"), ("groups", "folder", "yes")]
        wrong += [("deleted_groups", "id", v) for v in paths] + [("deleted_groups", "deleted", "gestern")]
        for where, key, value in wrong:
            data = json.loads(good)
            data[where][0][key] = value
            with self.assertRaises(ga.AccountError, msg=(where, key, value)):
                ga.check_store(data)
        for key, value in (("next_uid", 200000), ("next_gid", 300100), ("next_uid", None), ("pattern", "../{v}"),
                           ("school_write", "x"), ("accounts", {}), ("accounts", ["x"]), ("groups", None),
                           ("deleted_groups", "x"), ("version", 2)):
            with self.assertRaises(ga.AccountError, msg=(key, value)):
                ga.check_store(dict(json.loads(good), **{key: value}))
        data = json.loads(good)
        data["accounts"][1]["uid"] = data["accounts"][0]["uid"]
        self.assertRaises(ga.AccountError, ga.check_store, data)
        ga.check_store(json.loads(good))


if __name__ == "__main__":
    unittest.main()
