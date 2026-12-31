#!/usr/bin/python3
"""Unit tests of the tablets' apps on the school server
(server/goldfish_android.py and the requests of goldfish-server), without a VM:

    python3 -m unittest server/tests/test_android.py

The APKs in server/tests/apks/ are empty apps signed with keys that were
thrown away: org.example.school in version 1 and 2 by the same maker,
version 2 by somebody else, a part of an app, and one with the old signature.
"""

import hashlib
import http.client
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(REPO, part) for part in ("server", "system/usr/lib/goldfish", "classroom")]
import goldfish_android as ga  # noqa: E402
import goldfish_config as config  # noqa: E402
import goldfish_free_apps as free_apps  # noqa: E402

APKS = os.path.join(HERE, "apks")
MAKER = "04e06a107e13b67db9ec6bd694cfe0366f6cc22c2af195bdb143dfd4277ddfb3"
SCHOOL = "org.example.school"
SECRET = "https://downloads.example.org/app.apk?key=geheim"


def load_service():
    loader = importlib.machinery.SourceFileLoader("goldfish_server_service", os.path.join(REPO, "server/goldfish-server"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def file(*apps, **more):
    return {"version": 1, "apps": list(apps), **more}


def own(signer=MAKER):
    return {"package": SCHOOL, "source": "server", "signer": signer}


class CheckTest(unittest.TestCase):
    def problems(self, data):
        try:
            ga.read(data if isinstance(data, bytes) else json.dumps(data).encode())
            return ""
        except config.ConfigError as error:
            return str(error) + error.text(True)

    def test_good(self):
        colons = ":".join(MAKER[i:i + 2] for i in range(0, 64, 2)).upper()
        for data in ({"version": 1}, file(own(), {"package": "org.a.b", "source": "fdroid"}), file(own(colons)),
                     file({"package": "org.a.b", "source": SECRET, "signer": MAKER}),
                     file({"package": "org.a.b", "source": "https://[2001:db8::1]:8443/a", "signer": MAKER}),
                     file(kiosk={"enabled": True, "packages": ["org.a.b"]}, themed_icons=True,
                          factory_reset_accounts=["123456789012345678901"])):
            self.assertEqual(self.problems(data), "", data)

    def test_bad(self):
        for data, text in (
                ([], "must be an object"), ({"version": 2}, "version 2"), (b"{", "not valid"), (b"", "empty"),
                (b"[" * 100000, "nested"), (b"[" * 65 + b"]" * 65, "nested"),
                (b"[" * 64 + b"]" * 64, "must be an object"), (json.dumps("[" * 90).encode(), "must be an object"), (b" " * (ga.JSON_LIMIT + 1), "256 KiB"),
                (file(additional=1), "unknown key"), (file({"package": "x", "source": "fdroid"}), "not the package name"),
                (file({"package": "org.a.b"}), "\"source\" is missing"),
                (file({"package": "org.a.b", "source": "fdroid"}, {"package": "org.a.b", "source": "fdroid"}), "twice"),
                (file({"package": ga.OWN_PACKAGE, "source": "fdroid"}), "updates itself"),
                (file({"package": SCHOOL, "source": "server"}), "\"signer\" is missing"),
                (file(own("abc")), "SHA-256 fingerprint"), (file("text"), "must be an object"),
                (file(kiosk={"enabled": True}), "names no app"), (file(kiosk={"packages": []}), "\"enabled\" is missing"),
                (file(kiosk={"enabled": "yes"}), "true or false"), (file(themed_icons="yes"), "true or false"), (file(desktop_mode=True), "desktop_mode"),
                (file(factory_reset_accounts=["a@example.org"]), "not the e-mail address"),
                (file(factory_reset_accounts=["0" * 21]), "example value")):
            self.assertIn(text, self.problems(data), data)

    def test_addresses(self):
        for source in ("http://example.org/a", "ftp://example.org/a", "https://", "https://u:p@example.org/a",
                       "https://example.org/a#b", "https://example.org/ a", "https://example.org:99999/a", "server2",
                       "https://exa_mple.org/a", "https://[::1/a"):
            self.assertIn("is not \"fdroid\"", self.problems(file({"package": "org.a.b", "source": source, "signer": MAKER})),
                          source)

    def test_websites(self):
        good = {"version": 1, "web_apps": [{"url": "https://anton.app/", "name": "ANTON", "hosts": ["login.example.org"]},
                                           {"url": "http://plan.example.org:8080/a?b=c", "open": "window"},
                                           {"url": "https://meet.example.org", "open": "browser"}],
                "kiosk": {"enabled": True, "web_apps": ["https://ANTON.app:443", "https://meet.example.org/"]}}
        self.assertEqual(self.problems(good), "")
        for apps, kiosk, text in (
                ([{"url": "https://a.org"}, {"url": "https://A.org:443/"}], [], "listed twice"),
                ([{"url": "ftp://a.org/"}], [], "is not an http://"), ([{"url": "https://u:geheim@a.org/"}], [], "user name"),
                ([{"name": "x"}], [], "\"url\" is missing"), ([{"url": "https://a.org", "open": "tab"}], [], "not \"tab\""),
                ([{"url": "https://a.org", "hosts": ["*.b.org"]}], [], "name of a website"),
                ([{"url": "https://a.org", "x": 1}], [], "unknown key"), (["https://a.org"], [], "must be an object"),
                ([], ["a.org"], "is not an http://")):
            found = self.problems({"version": 1, "web_apps": apps, "kiosk": {"enabled": False, "web_apps": kiosk}})
            self.assertIn(text, found)
            self.assertNotIn("geheim", found)
        self.assertIn("names no app", self.problems({"version": 1, "kiosk": {"enabled": True, "web_apps": []}}))

    def test_start_screen(self):
        home = {"dock": ["com.android.chrome", "https://anton.app/"],
                "pages": [["http://plan.example.org:8080/a?b=c"], [{"folder": "Mathe 📚", "items": ["org.a.b"]}]]}
        sets = [{"name": name, "items": ["org.a.b", "https://anton.app"]} for name in ("Klassenarbeit", "Lesezeit")]
        self.assertEqual(self.problems(file(home=home, app_sets=sets)), "")
        self.assertEqual(self.problems(file(home={}, app_sets=[])), "")
        many = [f"org.a.b{number}" for number in range(201)]
        folder = {"folder": "Mathe", "items": ["org.a.b"]}
        for bad, text in (
                ([], "must be an object"), ({"grid": []}, "unknown key"), ({"pages": 1}, "must be a list"),
                ({"pages": [3]}, "must be a list"), ({"pages": [["org.a.b"], []]}, "a page is empty"),
                ({"all_apps": True}, "all_apps"),
                ({"dock": many[:5]}, "at most 4"), ({"pages": [many[:100], many[100:]]}, "at most 200 entries together"),
                ({"pages": [[name] for name in many[:21]]}, "at most 20 entries"),
                ({"pages": [[{"folder": "x", "items": many}]]}, "at most 200"), ({"dock": [folder]}, "text in quotation"),
                ({"dock": ["org.a.b"], "pages": [[folder]]}, "listed twice"),
                ({"dock": ["https://Anton.app:443"], "pages": [["https://anton.app/"]]}, "listed twice"),
                ({"pages": [[folder], [{"folder": " MATHE", "items": ["org.a.c"]}]]}, "the folder \"MATHE\" is listed twice"),
                ({"pages": [[{"folder": "x", "items": [folder]}]]}, "text in quotation"),
                ({"pages": [[{"folder": "x" * 41, "items": ["org.a.b"]}]]}, "at most 40 characters"),
                ({"pages": [[{"folder": "a\nb", "items": ["org.a.b"]}]]}, "in one line"),
                ({"pages": [[{"folder": "x", "items": []}]]}, "\"items\" is empty"), ({"pages": [[{}]]}, "\"folder\" is missing"),
                ({"dock": ["anton.app/"]}, "not the package name"), ({"dock": ["ftp://a.org/"]}, "is not an http://"),
                ({"dock": ["https://me:geheim@a.org/?key=geheim"]}, "without a user name")):
            found = self.problems(file(home=bad))
            self.assertIn(text, found, bad)
            self.assertNotIn("geheim", found)
        for bad, text in (
                ({}, "must be a list"), (["x"], "must be an object"), ([{"name": "x"}], "\"items\" is missing"),
                ([{"name": " ", "items": ["org.a.b"]}], "\"name\" is empty"),
                ([sets[0], {**sets[0], "name": "KLASSENARBEIT"}], "the app set \"KLASSENARBEIT\" is listed twice"),
                ([{"name": "x", "items": ["org.a.b", "org.a.b"]}], "listed twice"),
                ([{"name": f"x{number}", "items": ["org.a.b"]} for number in range(101)], "at most 100")):
            self.assertIn(text, self.problems(file(app_sets=bad)), bad)

    def test_notifications(self):
        app = {"package": "org.a.b", "source": "fdroid"}
        self.assertEqual(self.problems(file({**app, "notifications": True})), "")
        self.assertIn("\"notifications\" must be true or false", self.problems(file({**app, "notifications": 1})))

    def test_standard_list(self):
        fdroid = {"package": "org.a.b", "source": "fdroid"}
        for good in ({"add": [fdroid], "remove": ["music", "browser"]}, {"add": []}, {"remove": []}, {"extra": []},
                     {"add": [fdroid], "remove": ["music"], "extra": ["music-studio"]}):
            self.assertEqual(self.problems({"version": 1, **good}), "")
        for bad, text in (
                ({"apps": [], "add": []}, "\"add\" changes the standard list"), ({"apps": [], "remove": []}, "\"remove\" changes the standard list"),
                ({"add": [fdroid, fdroid]}, "is listed twice"), ({"add": {}}, "must be a list"), ({"remove": "music"}, "must be a list"),
                ({"remove": [3]}, "text in quotation"), ({"remove": ["music", "music"]}, "\"music\" is listed twice"),
                ({"remove": ["recorder"]}, "\"recorder\" is not in the standard list (there are: browser, documents, "),
                ({"remove": ["music-studio"]}, "\"music-studio\" is not in the standard list"),
                ({"extra": ["music"]}, "\"music\" is not an app that Guppy brings only on request (there are: music-studio)."), ({"extra": "music-studio"}, "must be a list"),
                ({"extra": ["music-studio", "music-studio"]}, "\"music-studio\" is listed twice"), ({"extra": [3]}, "text in quotation"),
                ({"apps": [], "extra": []}, "\"extra\" changes the standard list"), ({"basic_apps": True}, "unknown key")):
            self.assertIn(text, self.problems({"version": 1, **bad}), bad)

    def test_settings(self):
        def app(settings, package="org.a.b"):
            return file({"package": package, "source": "fdroid", "settings": settings})
        for good in ({}, {"A": True, "B": -2 ** 31, "C": "", "D": ["geheim", ""], "E": []}, {"n" * 200: "t" * 10000}):
            self.assertEqual(self.problems(app(good)), "")
        self.assertEqual(self.problems(app({"A": 1}, "com.android.chrome")), "")
        for bad, text in (({"A": 1.5}, "whole number"), ({"A": 2 ** 31}, "whole number"), ({"A": None}, "whole number"),
                          ({"A": {"geheim": 1}}, "whole number"), ({"A": ["geheim", 1]}, "text in quotation marks"),
                          (["geheim"], "must be an object"), ({f"K{i}": 1 for i in range(101)}, "at most 100"),
                          ({"n" * 201: 1}, "too long"), ({"": 1}, "too long"), ({"A": "geheim" * 1700}, "too long"),
                          ({"A": "\U0001f600" * 5001}, "too long"), ({"A": ["a"] * 1001}, "too long")):
            found = self.problems(app(bad))
            self.assertIn(text, found)
            self.assertNotIn("geheim", found)
        self.assertIn("parts of Android", self.problems(app({"A": 1}, "com.android.systemui")))

    def test_messages_hold_no_secret(self):
        text = self.problems(file({"package": "org.a.b", "source": "http://me:pass@example.org/a?key=geheim"}))
        self.assertNotIn("geheim", text)
        self.assertNotIn("pass@", text)


def free(package, name, german="", text="", german_text="", notes="", signer="ab" * 32):
    return [package, signer, name, german, text, german_text, notes]


class SearchTest(unittest.TestCase):
    def setUp(self):
        self.apps = free_apps.FreeApps(json.dumps({"version": 1, "time": 1, "apps": [
            free("org.krita", "Krita", text="Professional painting program", german_text="Professionelles Malprogramm"),
            free("org.example.paint", "Paint", text="Draw a picture", notes="ax"), free("org.example.oils", "Oil Paint"),
            free("org.example.practice", "Practice", german="Übung"), free("../x", "Path"), free("org.a.b", "Signer", signer="ab"),
            ["org.a.c"], None]}).encode())

    def names(self, text, **more):
        return [app["name"] for app in self.apps.search(text, **more)]

    def test_finds(self):
        self.assertEqual(self.names("paint"), ["Paint", "Oil Paint", "Krita"])
        self.assertEqual(self.names("PICTURE draw"), ["Paint"])
        self.assertEqual(self.names("ubung"), ["Übung"])
        self.assertEqual(self.names("practice"), ["Übung"])
        self.assertEqual(self.names("rofess"), ["Krita"])                     # inside a word, as nothing else fits
        self.assertEqual((self.names("p"), self.names(" "), self.names("path"), self.names("signer")), ([], [], [], []))
        self.assertEqual(len(self.names("example", most=2)), 2)

    def test_says(self):
        self.assertEqual(self.apps.search("krita")[0], {"package": "org.krita", "signer": "ab" * 32, "name": "Krita",
                                                        "text": "Professionelles Malprogramm", "notes": []})
        self.assertEqual(self.apps.search("draw")[0]["notes"], ["Zeigt Werbung."])

    def test_loads(self):
        import io
        for raw in (b"<html>", b"[]", b'{"version": 2, "apps": []}', b" " * (free_apps.LIMIT + 1)):
            with mock.patch.object(free_apps.cache, "open_url", lambda *_: io.BytesIO(raw)), self.assertRaises(ValueError):
                free_apps.load()
        with mock.patch.object(free_apps.cache, "guppy_updates", lambda: "https://guppy.example.org/x/app"):
            self.assertEqual(free_apps.address(), "https://guppy.example.org/x/apps/fdroid.json")


class ApkTest(unittest.TestCase):
    def test_reads(self):
        facts = ga.read_apk(APKS + "/app-2.apk")
        self.assertEqual((facts["package"], facts["version_code"], facts["version_name"], facts["signers"]),
                         (SCHOOL, 2, "2.0", [MAKER]))
        self.assertNotEqual(ga.read_apk(APKS + "/app-2-other.apk")["signers"], [MAKER])

    def test_refuses(self):
        for name, text in (("app-v1.apk", "old signature"), ("app-split.apk", "only one part")):
            with self.assertRaisesRegex(ga.ApkError, text):
                ga.read_apk(os.path.join(APKS, name))

    def bundle(self, *files, name="a.xapk", also=()):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = os.path.join(directory.name, name)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as bundle:
            for inside, file_name in files:
                bundle.write(os.path.join(APKS, file_name), inside)
            for inside, data in also:
                bundle.writestr(inside, data)
        return path

    def test_an_app_in_parts(self):
        for name, manifest in (("a.apks", "toc.pb"), ("a.xapk", "manifest.json"), ("a.apkm", "info.json")):
            path = self.bundle(("config.de.apk", "app-split.apk"), ("splits/base.apk", "app-1.apk"), name=name, also=[(manifest, "{}")])
            facts = ga.read_apk(path)
            self.assertEqual((facts["package"], facts["version_code"], facts["signers"], facts["size"]),
                             (SCHOOL, 1, [MAKER], os.path.getsize(path)))
            with open(path, "rb") as f:
                self.assertEqual(facts["sha256"], hashlib.sha256(f.read()).hexdigest())
            self.assertEqual(os.listdir(os.path.dirname(path)), [name])   # nothing unpacked is left

    def test_parts_that_do_not_belong_together(self):
        for other in ("app-2.apk", "app-2-other.apk"):
            with self.assertRaisesRegex(ga.ApkError, "do not belong together"):
                ga.read_apk(self.bundle(("base.apk", "app-1.apk"), ("config.de.apk", other)))
        with self.assertRaisesRegex(ga.ApkError, "only one part"):
            ga.read_apk(self.bundle(("config.de.apk", "app-split.apk")))
        with self.assertRaisesRegex(ga.ApkError, "old signature"):
            ga.read_apk(self.bundle(("base.apk", "app-1.apk"), ("config.de.apk", "app-v1.apk")))

    def test_hostile_files_in_parts(self):
        base = ("base.apk", "app-1.apk")
        path = self.bundle(base, also=[("../../evil.apk", "no app")])
        with self.assertRaisesRegex(ga.ApkError, "no complete"):
            ga.read_apk(path)
        self.assertEqual(os.listdir(os.path.dirname(path)), ["a.xapk"])
        with mock.patch.object(ga, "UNPACKED_MAX", 2 ** 20), self.assertRaisesRegex(ga.ApkError, "larger"):
            ga.read_apk(self.bundle(base, also=[("config.fr.apk", bytes(2 ** 21))]))   # a few KB in the file
        with self.assertRaisesRegex(ga.ApkError, "no complete"):
            ga.read_apk(self.bundle(base, also=[(f"{number}.txt", "") for number in range(ga.ENTRIES_IN_FILE)]))
        with open(path, "rb") as f:
            data = f.read()
        for at in range(0, len(data), 97):                                       # no other exception
            with open(path, "wb") as f:
                f.write(data[:at] + bytes([data[at] ^ 0xff]) + data[at + 1:])
            try:
                ga.read_apk(path)
            except ga.ApkError:
                pass

    def test_extra_files(self):
        for name in ("Android/obb/org.example.school/main.1.org.example.school.obb", "X.OBB"):
            with self.assertRaises(ga.ApkError) as caught:
                ga.read_apk(self.bundle(("base.apk", "app-1.apk"), also=[(name, "x")]))
            self.assertIn("extra files (OBB)", str(caught.exception))
            self.assertIn("Zusatzdateien (OBB)", caught.exception.text(True))

    def test_encrypted(self):
        with tempfile.NamedTemporaryFile(suffix=".apkm") as f:
            f.write(b"\x01" + os.urandom(5000))
            f.flush()
            with self.assertRaisesRegex(ga.ApkError, "encrypted"):
                ga.read_apk(f.name)

    def test_every_damaged_byte(self):
        with open(APKS + "/app-1.apk", "rb") as f:
            good = f.read()
        block = good.index(b"APK Sig Block 42")
        start = block + 16 - 24 - int.from_bytes(good[block - 8:block], "little") + 16
        with tempfile.TemporaryDirectory() as directory:
            path = directory + "/x.apk"

            def refused(data):
                with open(path, "wb") as f:
                    f.write(data)
                try:
                    ga.read_apk(path)
                    return False
                except ga.ApkError:
                    return True
            for at in [*range(0, start, 7), *range(block + 16, len(good), 3)]:   # everything the signature covers
                self.assertTrue(refused(good[:at] + bytes([good[at] ^ 1]) + good[at + 1:]), at)
            for at in range(start, block + 16, 5):                               # the block itself: no exception
                refused(good[:at] + bytes([good[at] ^ 0xff]) + good[at + 1:])
            for size in range(0, len(good), 211):
                self.assertTrue(refused(good[:size]), size)

    def test_ranges(self):
        for header, expected in (("bytes=0-9", (0, 9)), ("bytes=-10", (90, 99)), ("bytes=95-", (95, 99)),
                                 ("bytes=95-500", (95, 99)), ("bytes=-500", (0, 99)), ("", None), (None, None),
                                 ("bytes=0-1,4-5", None), ("bytes=-", None), ("lines=1-2", None)):
            self.assertEqual(ga.byte_range(header, 100), expected, header)
        for header in ("bytes=100-", "bytes=9-3", "bytes=-0"):
            with self.assertRaises(ValueError):
                ga.byte_range(header, 100)


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        for name, value in (("STORE", "/android.json"), ("APPS", "/android")):
            patch = mock.patch.object(ga, name, self.dir + value)
            patch.start()
            self.addCleanup(patch.stop)
        os.makedirs(ga.APPS)

    def upload(self, name):
        path = os.path.join(ga.APPS, ".upload")
        shutil.copy(os.path.join(APKS, name), path)
        return ga.take_apk(path)

    def test_store(self):
        self.assertIsNone(ga.load())
        data = file({"package": "org.a.b", "source": "fdroid"}, {"package": "org.a.c", "source": SECRET, "signer": MAKER})
        ga.put(data)
        self.assertEqual(ga.load(), data)
        self.assertEqual(ga.sources(), {"fdroid": ["org.a.b"], "addresses": [SECRET], "releases": []})
        self.assertEqual(os.stat(ga.STORE).st_mode & 0o777, 0o600)
        ga.put(None)
        ga.put(None)
        self.assertIsNone(ga.load())
        for damaged in (b"{", b'{"version": 9}', b"\xff\xfe\x00"):
            with open(ga.STORE, "wb") as f:
                f.write(damaged)
            self.assertIsNone(ga.load())

    def test_sources_of_the_standard_list(self):
        brave = sorted(ga.STANDARD_ADDRESSES["browser"])
        every = sorted(package for name, package in ga.STANDARD_APPS.items() if name not in ("browser", *ga.STANDARD_RELEASES))
        releases = [{"repository": "bearcraft-studios/tooncraft", "file": "tooncraft-{version}-android-arm64.apk"},
                    {"repository": "bearcraft-studios/tooncraft", "file": "tooncraft-{version}-android-legacy-armeabi-v7a.apk"},
                    {"repository": "bearcraft-studios/procraft", "file": "procraft-{version}-android-arm64.apk"},
                    {"repository": "bearcraft-studios/procraft", "file": "procraft-{version}-android-legacy-armeabi-v7a.apk"},
                    {"repository": "bearcraft-studios/capcraft-android", "file": "capcraft-android-{version}.apk"}]
        honeydew = {"repository": "daijro/honeydew", "file": "honeydew-android-{version}-arm.apk"}
        self.assertIn("com.github.libretube", every)
        for data in (None, {"version": 1}, {"version": 1, "kiosk": {"enabled": False}}):
            ga.put(data)
            self.assertEqual(ga.sources(), {"fdroid": every, "addresses": brave, "releases": releases})
        math = {"package": "org.fossify.math", "source": SECRET, "signer": MAKER}
        ga.put({"version": 1, "add": [math, {"package": "org.a.b", "source": "fdroid"}], "remove": ["music", "browser", "youtube", "localsend", "animation"]})
        self.assertEqual(ga.sources(), {"addresses": [SECRET], "fdroid": ["org.a.b", "org.fossify.calendar", "org.fossify.camera",
                                        "org.fossify.clock", "org.fossify.documents", "org.fossify.gallery", "org.fossify.notes"],
                                        "releases": releases[2:]})
        ga.put({"version": 1, "extra": ["music-studio"]})
        self.assertEqual(ga.sources(), {"fdroid": every, "addresses": brave, "releases": [*releases, honeydew]})
        own = {"package": "dev.daijro.honeydew", "source": SECRET, "signer": MAKER}         # an entry of the school's own wins
        ga.put({"version": 1, "add": [own], "extra": ["music-studio"]})
        self.assertEqual(ga.sources(), {"fdroid": every, "addresses": sorted([*brave, SECRET]), "releases": releases})
        self.assertEqual(ga.clean_sources({"fdroid": [], "addresses": [], "releases": releases})["releases"], releases)
        ga.put(file())
        self.assertEqual(ga.sources(), {"fdroid": [], "addresses": [], "releases": []})
        ga.put(None)

    def test_sources_of_another_server(self):
        sent = {"fdroid": ["org.a.b", "../x", 5], "addresses": ["http://example.org/", "file:///etc/passwd", SECRET],
                "releases": [{"repository": "a/b", "file": "b-{version}.apk", "more": 1}, {"repository": "a/b/../c", "file": "b-{version}.apk"},
                             {"repository": "a/b", "file": "../{version}.apk"}, {"repository": "a/b", "file": "b.apk"}, "a/b", {}]}
        self.assertEqual(ga.clean_sources(sent), {"fdroid": ["org.a.b"], "addresses": [SECRET],
                                                  "releases": [{"repository": "a/b", "file": "b-{version}.apk"}]})
        self.assertEqual(ga.clean_sources({"fdroid": [], "addresses": []})["releases"], [])       # an older server
        for wrong in (None, [], {"fdroid": "org.a.b"}):
            self.assertEqual(ga.clean_sources(wrong), {"fdroid": [], "addresses": [], "releases": []})

    def test_uploads(self):
        with self.assertRaisesRegex(ga.ApkError, "not in the list") as caught:
            self.upload("app-1.apk")
        ga.add_entry(caught.exception.entry)
        self.assertEqual(ga.load(), {"version": 1, "add": [own()]})
        self.assertEqual(self.upload("app-1.apk")["version_code"], 1)
        with self.assertRaisesRegex(ga.ApkError, "somebody else"):
            self.upload("app-2-other.apk")
        self.assertEqual(self.upload("app-2.apk")["version_code"], 2)
        with self.assertRaisesRegex(ga.ApkError, "newer version"):
            self.upload("app-1.apk")
        self.assertEqual([(a["package"], a["version_code"]) for a in ga.apps_answer()["apps"]], [(SCHOOL, 2)])
        ga.put(file({**own("ab" * 32), "source": "fdroid", "settings": {"A": 1}}))
        ga.add_entry(ga.uploaded()[SCHOOL])
        self.assertEqual(ga.load(), file({**own(), "settings": {"A": 1}}))   # its settings stay
        ga.put(None)
        self.assertEqual(ga.apps_answer(), {"apps": []})   # no list names it any more
        ga.drop_apk(SCHOOL)
        self.assertEqual(ga.uploaded(), {})
        self.assertFalse(os.path.exists(ga.apk_path(SCHOOL)))

    def test_free_apps(self):
        krita = {"package": "org.krita", "source": "fdroid", "signer": "ab" * 32}
        self.addCleanup(ga.put, None)
        ga.put(None)
        ga.add_free("org.krita", "ab" * 32)
        ga.add_free("org.krita", "cd" * 32)                                   # is there already
        self.assertEqual(ga.load(), {"version": 1, "add": [krita]})
        self.assertIn("org.krita", ga.sources()["fdroid"])
        ga.add_free(ga.STANDARD_APPS["notes"], "ab" * 32)                     # every tablet has it anyway
        self.assertEqual(ga.load(), {"version": 1, "add": [krita]})
        ga.put({"version": 1, "remove": ["notes", "music"]})
        ga.add_free(ga.STANDARD_APPS["notes"], "ab" * 32)
        self.assertEqual(ga.load(), {"version": 1, "remove": ["music"]})
        ga.add_free(ga.STANDARD_APPS["music"], "ab" * 32)
        self.assertEqual(ga.load(), {"version": 1})
        ga.put(file(own()))
        ga.add_free("org.krita", "ab" * 32)
        self.assertEqual(ga.load(), file(own(), krita))                       # a whole list of its own
        ga.drop_free(SCHOOL)                                                  # not one of F-Droid
        ga.drop_free("org.krita")
        self.assertEqual(ga.load(), file(own()))
        for package, signer in (("../x", "ab" * 32), ("org.krita", "ab"), ("org.krita", "")):
            with self.assertRaises(ValueError):
                ga.add_free(package, signer)

    def test_extra_apps(self):
        page = ga.Admin()
        self.addCleanup(ga.put, None)

        def switch(name, on):
            return page.answer({"command": "tablets_extra", "name": name, "on": on})

        def offered():
            return page.answer({"command": "tablets_status"})["extra"]
        ga.put(None)
        with mock.patch.object(ga.gs, "SERVER_SETTINGS", self.dir + "/none"):
            self.assertEqual(offered(), {"music-studio": False})
            self.assertNotIn("dev.daijro.honeydew", ga.chosen())
            for _twice in range(2):
                self.assertEqual(switch("music-studio", True), {"ok": True})
                self.assertEqual(ga.load(), {"version": 1, "extra": ["music-studio"]})
            self.assertEqual(offered(), {"music-studio": True})
            self.assertIn("dev.daijro.honeydew", ga.chosen())
            self.assertEqual(switch("music-studio", False), {"ok": True})
            self.assertEqual(ga.load(), {"version": 1})
            self.assertIn("error", switch("music", True))
            ga.put(file(own()))                                               # a whole list of its own
            self.assertEqual(offered(), {})
            self.assertIn("error", switch("music-studio", True))
            self.assertEqual(ga.load(), file(own()))

    def made(self, name, content):
        """A file with these bytes, or a ZIP file with [(name inside, test APK)]. Its path."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = os.path.join(directory.name, name)
        if isinstance(content, bytes):
            with open(path, "wb") as f:
                f.write(content)
        else:
            with zipfile.ZipFile(path, "w") as bundle:
                for inside, apk in content:
                    bundle.write(os.path.join(APKS, apk), inside)
        return path

    def test_page(self):
        import base64
        page = ga.Admin()

        def ask(command, **more):
            return page.answer({"command": "tablets_" + command, **more})

        def send(name):
            with open(os.path.join(APKS, name), "rb") as f:
                data = f.read()
            pieces = [data[i:i + 3000] for i in range(0, len(data), 3000)]
            for index, piece in enumerate(pieces):
                answer = ask("upload", data=base64.b64encode(piece).decode(), first=index == 0, last=index == len(pieces) - 1)
            return answer
        shutil.rmtree(ga.APPS)
        with mock.patch.object(ga.gs, "SERVER_SETTINGS", self.dir + "/none"):
            self.assertEqual(ask("status"), {"file": None, "apps": [], "missing": [], "distribute": False,
                                             "chosen": sorted(ga.STANDARD_APPS.values()), "extra": {"music-studio": False}})
            self.assertIn("Zeile 1", ask("put", text='{"version": 2}')["error"])
            self.assertEqual(ask("get"), {"error": "Keine Datei vorhanden."})
            self.assertEqual(ask("put", text=json.dumps(file(
                {"package": "org.a.b", "source": "fdroid"}, kiosk={"enabled": True, "packages": ["org.a.b"]}))),
                             {"ok": True})
            answer = send("app-1.apk")
            self.assertTrue(answer["unlisted"])
            self.assertEqual(ask("add")["app"]["version_code"], 1)
            self.assertNotIn("unlisted", send("app-2.apk"))
            self.assertIn("jemand anderem", send("app-2-other.apk")["error"])
            self.assertIn("alte Signatur", send("app-v1.apk")["error"])
            self.assertIn("verschlüsselt", send(self.made("a.apkm", b"\x01" + bytes(9000)))["error"])
            with open(ga.APPS + "/index.json", "rb") as f:
                kept = f.read()
            parts = [("base.apk", "app-2.apk"), ("main.2.org.example.school.obb", "app-1.apk")]
            self.assertIn("Zusatzdateien", send(self.made("a.xapk", parts))["error"])
            with open(ga.APPS + "/index.json", "rb") as f:
                self.assertEqual(f.read(), kept)          # the version before stays
            self.assertNotIn(".upload", os.listdir(ga.APPS))
            self.assertEqual(send(self.made("b.xapk", parts[:1]))["app"]["version_code"], 2)
            status = ask("status")
            self.assertEqual(status["file"], {"apps": ["org.a.b", SCHOOL], "kiosk": ["org.a.b"], "unsigned": ["org.a.b"], "free": ["org.a.b"]})
            self.assertEqual(status["chosen"], ["org.a.b", SCHOOL])
            self.assertEqual([(a["version_code"], a["listed"]) for a in status["apps"]], [(2, True)])
            self.assertEqual(json.loads(ask("get")["text"])["apps"], [{"package": "org.a.b", "source": "fdroid"}, own()])
            self.assertEqual(ask("drop", package=SCHOOL), {"ok": True})
            self.assertEqual(ask("status")["missing"], [SCHOOL])
            self.assertEqual(sorted(os.listdir(ga.APPS)), ["index.json"])
            for wrong in ("add", "nothing", "", "upload"):
                self.assertIn("error", ask(wrong, data="%"))


class RequestTest(StoreTest):
    """The original request handler of goldfish-server, over plain HTTP."""

    def setUp(self):
        super().setUp()
        from http.server import ThreadingHTTPServer
        self.service = load_service()
        gs, gc = self.service.gs, self.service.gc
        for where, name, value in ((gs, "DEVICES", self.dir + "/devices.json"), (gs, "SERVER_SETTINGS", self.dir + "/settings.json"),
                                   (gc, "CACHES_ON_SERVER", self.dir + "/caches.json"), (self.service, "log", lambda text: None),
                                   (gs, "school_settings", lambda _config: ({"desktop": {"version": 1}}, None))):
            patch = mock.patch.object(where, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        with open(self.dir + "/settings.json", "w", encoding="utf-8") as f:
            f.write('{"distribute": true}')
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.service.Handler)
        self.server.roles, self.server.devices = ["server"], self.service.Devices()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.tokens = {}
        for name, room in (("r12-01", "R12"), ("r13-01", "r13"), ("cache", "")):
            self.tokens[name] = self.server.devices.pair(name.replace("-", ""), name)
            self.server.devices.report(self.tokens[name], {"name": name, "room": room})
        gc.announce("cache", {"name": "cache", "address": "cache.local", "fingerprint": "a" * 64})
        gc.approve("cache", "a" * 64)

    def get(self, path, name="r12-01", **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        if name:
            headers["Authorization"] = "Bearer " + self.tokens[name]
        connection.request("GET", path, headers={k.replace("_", "-"): v for k, v in headers.items()})
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response.status, response.headers, body

    def test_android_in_the_settings(self):
        self.assertNotIn("android", json.loads(self.get("/v1/settings")[2])["files"])
        ga.put(file(own()))
        _status, headers, body = self.get("/v1/settings")
        self.assertEqual(json.loads(body)["files"], {"desktop": {"version": 1}, "android": file(own())})
        self.assertEqual(self.get("/v1/settings", If_None_Match=headers["ETag"])[0], 304)
        ga.put(file())
        self.assertEqual(self.get("/v1/settings", If_None_Match=headers["ETag"])[0], 200)

    def test_uploaded_file(self):
        ga.put(file(own()))
        self.upload("app-2.apk")
        with open(APKS + "/app-2.apk", "rb") as f:
            data = f.read()
        listed = json.loads(self.get("/v1/android/apps")[2])["apps"][0]
        self.assertEqual((listed["version_code"], listed["sha256"]), (2, hashlib.sha256(data).hexdigest()))
        path = f"/v1/android/apps/{SCHOOL}.apk"
        status, headers, body = self.get(path)
        self.assertEqual((status, body), (200, data))
        self.assertEqual(self.get(path, If_None_Match=headers["ETag"])[0], 304)
        status, headers, body = self.get(path, Range="bytes=100-199")
        self.assertEqual((status, body, headers["Content-Range"]), (206, data[100:200], f"bytes 100-199/{len(data)}"))
        self.assertEqual(self.get(path, Range=f"bytes={len(data)}-")[0], 416)

    def test_only_for_those_who_may(self):
        ga.put(file({"package": "org.a.b", "source": SECRET, "signer": MAKER}))
        for path in ("/v1/android/apps", f"/v1/android/apps/{SCHOOL}.apk", "/v1/android/sources"):
            self.assertEqual(self.get(path, None)[0], 401, path)
        self.assertEqual(self.get("/v1/android/sources")[0], 403)
        self.assertEqual(json.loads(self.get("/v1/android/sources", "cache")[2])["addresses"], [SECRET])
        for path in ("/v1/android/", "/v1/android/apps/../../devices.json", "/v1/android/apps/..%2Fx.apk",
                     "/v1/android/apps/index.json", "/v1/android/apps/org.a.b.apk"):
            self.assertEqual(self.get(path)[0], 404, path)
        self.server.roles = ["cache"]
        self.assertEqual(self.get("/v1/android/apps")[0], 404)


if __name__ == "__main__":
    unittest.main()
