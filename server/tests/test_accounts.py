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

import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(REPO, "server")]
import goldfish_accounts as ga  # noqa: E402
import goldfish_server_accounts as gsa  # noqa: E402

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
        self.assertNotIn(first, stored)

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
        self.service.admin({"command": "delete_account", "id": self.pupil["id"]})
        self.assertEqual(self.call("/v1/account/signin", username="paula.beispiel", password="geheim-123")[0], 403)
        self.assertEqual(self.call("/v1/account/drives", session=answer["session"])[0], 401)
        self.assertEqual(self.store.samba_users(), [])
        # The username stays taken while the files are kept.
        again = self.store.new_account("Paula", "Beispiel", "pupil")
        self.assertEqual(again["username"], "paula.beispiel2")


class Appearance(SignIn):
    """Darstellung: the four values of an account, its own only."""

    def setUp(self):
        super().setUp()
        index = os.path.join(self.dir, "wallpapers.json")
        with open(index, "w", encoding="utf-8") as f:
            json.dump([{"id": "beach", "file": "beach.jpg", "name": {"de": "Strand", "en": "Beach"}}], f)
        p = mock.patch.object(ga, "WALLPAPERS", index)
        p.start()
        self.addCleanup(p.stop)

    def session(self, account, password):
        self.first_sign_in(account, password)
        _, answer = self.call("/v1/account/signin", username=account["username"], password=password)
        return answer

    def test_store_and_read_back(self):
        answer = self.session(self.pupil, "geheim-123")
        self.assertEqual(answer["appearance"], {})
        value = {"style": "dark", "accent": "teal", "wallpaper": "beach", "mouse_speed": 0.25,
                 "touchpad_speed": -1, "layout": "dock"}
        status, stored = self.call("/v1/account/appearance", session=answer["session"], appearance=value)
        self.assertEqual(status, 200)
        self.assertEqual(stored["appearance"], dict(value, touchpad_speed=-1.0))
        # Kept with the account in the store (and so in the backup), and given at the next sign-in.
        with open(self.store.path, encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual([a.get("appearance") for a in saved["accounts"] if a["id"] == self.pupil["id"]],
                         [stored["appearance"]])
        _, again = self.call("/v1/account/signin", device="dev2", username="paula.beispiel", password="geheim-123")
        self.assertEqual(again["appearance"], stored["appearance"])
        self.assertEqual(self.call("/v1/account/appearance", device="dev2", session=again["session"])[1],
                         stored)
        # A partial one replaces the whole: a missing key is the school's default again.
        status, stored = self.call("/v1/account/appearance", session=answer["session"],
                                   appearance={"wallpaper": "school"})
        self.assertEqual((status, stored["appearance"]), (200, {"wallpaper": "school"}))

    def test_refused_values(self):
        answer = self.session(self.pupil, "geheim-123")
        for bad in ({"style": "blue"}, {"accent": "black"}, {"wallpaper": "../etc/passwd"},
                    {"wallpaper": "own.jpg"}, {"mouse_speed": 1.5}, {"mouse_speed": True},
                    {"touchpad_speed": "0.2"}, {"touchpad_speed": float("nan")}, {"font": "big"},
                    {"layout": "Dock"}, {"layout": "menu"}, {"layout": None},
                    ["style", "dark"], "dark"):
            status, refused = self.call("/v1/account/appearance", session=answer["session"], appearance=bad)
            self.assertEqual(status, 400, bad)
        self.assertNotIn("appearance", self.pupil)

    def test_own_account_only(self):
        pupil = self.session(self.pupil, "geheim-123")
        teacher = self.session(self.teacher, "lehrer-pass")
        self.call("/v1/account/appearance", session=teacher["session"], appearance={"style": "dark"})
        # The request names no account: whatever else it carries, the session decides.
        status, answer = self.call("/v1/account/appearance", session=pupil["session"], account=self.teacher["id"],
                                   username="konrad.beispiel", appearance={"accent": "red"})
        self.assertEqual((status, answer["appearance"]), (200, {"accent": "red"}))
        self.assertEqual(self.teacher["appearance"], {"style": "dark"})
        # No session, a session of another device, a first password not yet changed: nothing.
        self.assertEqual(self.call("/v1/account/appearance", appearance={"style": "dark"})[0], 401)
        self.assertEqual(self.call("/v1/account/appearance", device="other", session=pupil["session"])[0], 401)
        reset = self.service.reset(self.teacher)
        _, change = self.call("/v1/account/signin", username="konrad.beispiel", password=reset)
        self.assertEqual(change["state"], "change")
        self.assertEqual(self.call("/v1/account/appearance", session=change["session"])[0], 403)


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

    def test_bad_csv(self):
        for text in ("vorname;nachname\nA;B\n", "vorname;nachname;rolle\nA;B;Hausmeister\n",
                     "id;vorname;nachname;rolle\n1;A;B;Admin\n1;C;D;Admin\n"):
            with self.assertRaises(ga.AccountError):
                ga.parse_csv(text)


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
        full = self.store.samba_config(read_only=True)["shares"]
        self.assertTrue(all(s["options"]["read only"] == "yes" and "write list" not in s["options"]
                            for s in full.values()))


if __name__ == "__main__":
    unittest.main()
