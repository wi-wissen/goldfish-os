#!/usr/bin/python3
"""Unit tests of the tablets' apps on a cache
(server/goldfish_android_cache.py), without a VM and without the internet:

    python3 -m unittest server/tests/test_android_cache.py

A server here plays F-Droid, a publisher and Guppy's page. NginxTest puts
the real nginx.conf in front, as at a school. It needs openssl and nginx:
GOLDFISH_NGINX is the command that starts one with "-c FILE" (default: nginx
if it is installed). DIR in it becomes the directory with its files, so the
pinned image works too (.github/workflows/test-android.yml).
"""

import hashlib
import http.client
import json
import os
import shlex
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(REPO, part) for part in ("server", "system/usr/lib/goldfish")]
import goldfish_android as ga  # noqa: E402
import goldfish_android_cache as gac  # noqa: E402
import goldfish_cache as gc  # noqa: E402

CHECK_SOURCE_URL = gc.check_source_url
APP = "org.example.free"


def apk(size=3 * 2 ** 20):
    return b"PK\x03\x04" + os.urandom(size)


class Large:
    """An app that nobody holds in memory: Honeydew has this size."""
    size = 793_723_041

    def __init__(self):
        self.piece = b"PK\x03\x04" + os.urandom(2 ** 20 - 4)

    def pieces(self):
        for start in range(0, self.size, len(self.piece)):
            yield self.piece[:self.size - start]

    def sha256(self):
        digest = hashlib.sha256()
        for piece in self.pieces():
            digest.update(piece)
        return digest.hexdigest()


class Publisher(BaseHTTPRequestHandler):
    """F-Droid (/f), a publisher (/p), Guppy (/g)."""

    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        web = self.server.web
        with web.lock:
            web.requests.append((self.path, self.headers.get("Range"), self.headers.get("If-None-Match")))
        if web.off:
            self.connection.close()
            return
        time.sleep(web.delay)
        target = web.redirects.get(self.path)
        if target:
            self.send_response(302)
            self.send_header("Location", target)
            self.end_headers()
            return
        data = web.files.get(self.path)
        if isinstance(data, Large):
            self.send_response(200)
            self.send_header("Content-Length", str(data.size))
            self.end_headers()
            for piece in data.pieces():
                self.wfile.write(piece)
            return
        if data is None:
            self.send_error(404)
            return
        etag = '"' + hashlib.sha256(data).hexdigest()[:12] + '"'
        if web.marks and self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.end_headers()
            return
        part = ga.byte_range(self.headers.get("Range"), len(data))
        self.send_response(206 if part else 200)
        if part:
            self.send_header("Content-Range", f"bytes {part[0]}-{part[1]}/{len(data)}")
            data = data[part[0]:part[1] + 1]
        elif web.marks:
            self.send_header("ETag", etag)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data[:len(data) // 2] if self.path in web.cut else data)


class Web:
    def __init__(self):
        self.lock = threading.Lock()
        self.files, self.redirects, self.requests, self.cut = {}, {}, [], set()
        self.off, self.delay, self.marks = False, 0, True
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Publisher)
        self.server.web, self.server.daemon_threads = self, True
        self.server.handle_error = lambda *_: None
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def fdroid(self, versions, suggested):
        """VERSIONS: {code: (name, contents)}."""
        self.files[f"/f/api/v1/packages/{APP}"] = json.dumps({
            "packageName": APP, "suggestedVersionCode": suggested,
            "packages": [{"versionName": name, "versionCode": code} for code, (name, _d) in sorted(versions.items())]}).encode()
        for code, (_name, data) in versions.items():
            self.files[f"/f/repo/{APP}_{code}.apk"] = data

    def guppy(self, data, digest=None):
        self.files["/g/stable.json"] = json.dumps({"version_code": 2, "url": self.base + "/g/v2/guppy.apk",
                                                   "sha256": digest or hashlib.sha256(data).hexdigest()}).encode()
        self.redirects["/g/v2/guppy.apk"] = self.base + "/g/signed?token=" + os.urandom(4).hex()
        self.files[self.redirects["/g/v2/guppy.apk"][len(self.base):]] = data

    def count(self, path):
        with self.lock:
            return sum(1 for p, _r, _e in self.requests if p.startswith(path))

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Base(unittest.TestCase):
    port = 0

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.web = Web()
        self.addCleanup(self.web.close)
        self.log = []
        self.fixed = self.web.base + "/p/app.apk?key=geheim"
        self.lists = {"fdroid": [APP], "addresses": [self.fixed]}
        for where, name, value in (
                (gc, "CACHE_DATA", self.dir), (gc, "APPS_DATA", self.dir + "/apps"), (gc, "CACHE_STATE", self.dir + "/state"),
                (gc, "IMAGE_DATA", self.dir + "/image"), (gc, "EXTRA_DATA", self.dir + "/extra-data"),
                (gc, "ANDROID_DATA", self.dir + "/android"), (gc, "check_source_url", self.check_url),
                (ga, "is_address", lambda text: True), (gac, "FDROID", self.web.base + "/f"), (gac, "GITHUB", self.web.base), (gac, "PORT", self.port)):
            patch = mock.patch.object(where, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.start()

    def check_url(self, url):
        if not url.startswith(self.web.base):
            raise ValueError(f"not a public host: {url}")

    def start(self):
        self.store = gac.Store(sources=lambda: self.lists, guppy=self.web.base + "/g", log=self.log.append)
        self.server = gac.start(self.log.append, self.store)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.address = self.server.server_address

    def connection(self):
        return http.client.HTTPConnection(*self.address, timeout=30)

    def get(self, url, **headers):
        """(status, headers, contents) as a tablet hears them: asks again after 503."""
        for _ in range(100):
            connection = self.connection()
            connection.request("GET", "/android/" + gac.id_of(url), headers={k.replace("_", "-"): v for k, v in headers.items()})
            response = connection.getresponse()
            status, found, body = response.status, response.headers, response.read()
            connection.close()
            if status != 503:
                return status, found, self.contents(found, body)
            self.assertTrue(found["Retry-After"].isdigit())
            time.sleep(0.05)
        raise AssertionError("still loading")

    def contents(self, headers, body):
        """Without nginx: the file it would send."""
        kept = headers.get("X-Accel-Redirect")
        if not kept:
            return body
        with open(self.dir + "/android/" + kept.rsplit("/", 1)[1], "rb") as f:
            return f.read()

    def many(self, url, count=10):
        answers = [None] * count

        def one(index):
            answers[index] = self.get(url)
        threads = [threading.Thread(target=one, args=(i,)) for i in range(count)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return answers

    def later(self, seconds):
        """As if the kept files were SECONDS older."""
        for name in os.listdir(self.dir + "/android"):
            path = os.path.join(self.dir, "android", name)
            os.utime(path, (time.time() - seconds,) * 2)
            if name.endswith(".json"):
                data = gc.read_json(path)
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({**data, "checked": data["checked"] - seconds}, f)
                os.utime(path, (time.time() - seconds,) * 2)
        self.store.forget()
        self.store.failed.clear()
        self.store.gone.clear()

    def index(self):
        return f"{gac.FDROID}/api/v1/packages/{APP}"

    def release(self, tag, data, repository="studio/draw", moved=None):
        """The newest release at GitHub. The address a tablet asks for."""
        version = tag.removeprefix("v")
        self.web.redirects[f"/{repository}/releases/latest"] = f"{self.web.base}/{moved or repository}/releases/tag/{tag}"
        path = f"/{moved or repository}/releases/download/{tag}/draw-{version}-arm64.apk"
        self.web.files[path] = data
        return self.web.base + path

    def build(self, code):
        return f"{gac.FDROID}/repo/{APP}_{code}.apk"


class Checks(Base):
    """What a tablet sees; NginxTest runs the same through nginx."""

    def test_ten_tablets_one_download(self):
        data = apk()
        self.web.files["/p/app.apk?key=geheim"] = data
        self.web.fdroid({5: ("2.0", data)}, 5)
        self.web.delay = 0.3
        with mock.patch.object(gac, "WAIT", 0.1):     # they also hear 503 and ask again
            for url in (self.fixed, self.index(), self.build(5)):
                answers = self.many(url)
                self.assertEqual({a[0] for a in answers}, {200}, url)
                self.assertEqual(len({a[2] for a in answers}), 1)
        self.assertEqual([self.web.count(p) for p in ("/p/", "/f/api", "/f/repo")], [1, 1, 1])
        self.assertEqual(self.get(self.fixed)[2], data)

    def test_loaded_since_a_request_looked(self):
        self.web.fdroid({5: ("2.0", apk())}, 5)
        for url, name in ((self.index(), "/f/api"), (self.build(5), "/f/repo")):
            self.assertEqual(self.get(url)[0], 200)
            key = gac.id_of(url)
            self.assertIsNone(self.store.ensure(key, lambda: self.store.load(key, self.store.entry(key))).error)
            self.assertEqual(self.web.count(name), 1, url)

    def test_marks_and_parts(self):
        data = self.web.files["/p/app.apk?key=geheim"] = apk()
        status, headers, body = self.get(self.fixed)
        mark = '"' + hashlib.sha256(data).hexdigest()[:12] + '"'       # the publisher's own
        self.assertEqual((status, headers["ETag"], body), (200, mark, data))
        self.assertEqual(self.get(self.fixed, If_None_Match=mark)[0], 304)
        self.assertEqual(self.get(self.fixed, If_None_Match='"other"')[0], 200)
        self.assertEqual(self.web.count("/p/"), 1)

    def test_parts_of_a_build_nobody_needs(self):
        data = apk()
        self.web.fdroid({5: ("2.0", data), 6: ("2.0", data)}, 5)
        self.get(self.index())
        for _ in range(3):
            status, headers, body = self.get(self.build(6), Range="bytes=-65536")
            self.assertEqual((status, body), (206, data[-65536:]))
            self.assertEqual(headers["Content-Range"], f"bytes {len(data) - 65536}-{len(data) - 1}/{len(data)}")
        self.assertEqual([r for p, r, _e in self.web.requests if "/repo/" in p], ["bytes=-65536"])
        self.web.off = True
        self.assertEqual(self.get(self.build(6), Range="bytes=-65536")[2], data[-65536:])
        self.assertEqual(self.get(self.build(6), Range="bytes=0-9")[0], 502)

    def test_without_internet(self):
        data = apk()
        self.web.files["/p/app.apk?key=geheim"] = data
        self.web.fdroid({5: ("2.0", data)}, 5)
        self.web.guppy(data)
        urls = [self.index(), self.build(5), self.fixed, self.web.base + "/g/stable.json", self.web.base + "/g/v2/guppy.apk"]
        for url in urls:
            self.assertEqual(self.get(url)[0], 200, url)
        self.web.off = True
        self.later(5 * 86400)
        for url in urls:
            self.assertEqual(self.get(url)[0], 200, url)
        self.assertEqual(self.get(self.fixed)[2], data)

    def test_new_version_at_a_fixed_address(self):
        old = self.web.files["/p/app.apk?key=geheim"] = apk()
        self.get(self.fixed)
        self.later(gac.FRESH + 1)
        self.assertEqual(self.get(self.fixed)[2], old)
        self.assertIsNotNone(self.web.requests[-1][2])            # asked with the mark, answered 304
        new = self.web.files["/p/app.apk?key=geheim"] = apk()
        self.assertEqual(self.get(self.fixed)[2], old)            # fresh again: not asked
        self.later(gac.FRESH + 1)
        self.assertEqual(self.get(self.fixed)[2], new)
        self.assertEqual(self.web.count("/p/"), 3)

    def test_publisher_without_marks(self):
        self.web.marks = False
        data = self.web.files["/p/app.apk?key=geheim"] = apk()
        mark = self.get(self.fixed)[1]["ETag"]
        self.assertEqual(self.get(self.fixed, If_None_Match=mark)[0], 304)
        self.later(gac.FRESH + 1)
        self.assertEqual(self.get(self.fixed)[2], data)
        self.assertEqual(self.web.count("/p/"), 1)                # not loaded every ten minutes
        self.later(gac.FRESH_UNMARKED)
        self.get(self.fixed)
        self.assertEqual(self.web.count("/p/"), 2)

    def test_guppy(self):
        data = apk()
        self.web.guppy(data)
        url = self.web.base + "/g/v2/guppy.apk"
        self.assertEqual(self.get(url)[0], 404)                   # stable.json was not read yet
        self.assertEqual(self.get(self.web.base + "/g/stable.json")[0], 200)
        self.assertEqual(self.get(url)[2], data)                  # the redirect is followed here
        self.assertEqual(self.get(self.web.base + "/g/testing.json")[0], 404)

    def test_guppy_wrong_sum(self):
        self.web.guppy(apk(), digest="0" * 64)
        self.get(self.web.base + "/g/stable.json")
        self.assertEqual(self.get(self.web.base + "/g/v2/guppy.apk")[0], 502)

    def test_no_open_proxy(self):
        self.web.files["/p/other.apk"] = apk()
        self.web.fdroid({5: ("2.0", apk()), 4: ("1.0", apk())}, 5)
        self.get(self.index())
        for url in (self.web.base + "/p/other.apk", self.build(4), self.build(6), "https://example.org/"):
            self.assertEqual(self.get(url)[0], 404, url)
        for path in ("/android/", "/android/x", "/android/" + "A" * 64, "/android/" + "0" * 63, "/android/" + "0" * 64 + "/x",
                     "/android-files/", "/android/" + gac.id_of(self.index()) + ".json"):
            connection = self.connection()
            connection.request("GET", path)
            self.assertEqual(connection.getresponse().status, 404, path)
            connection.close()
        self.assertEqual([p for p, _r, _e in self.web.requests], [f"/f/api/v1/packages/{APP}"])

    def test_nothing_wrong_is_kept(self):
        self.web.files["/p/app.apk?key=geheim"] = b"<html>blocked by the web filter</html>"
        self.web.files[f"/f/api/v1/packages/{APP}"] = b"<html>"
        self.assertEqual((self.get(self.fixed)[0], self.get(self.index())[0]), (502, 502))
        self.later(gac.PAUSE)
        self.web.files["/p/app.apk?key=geheim"] = apk()
        self.web.cut.add("/p/app.apk?key=geheim")
        self.assertEqual(self.get(self.fixed)[0], 502)
        self.assertEqual(os.listdir(self.dir + "/android"), [])


class CacheTest(Checks):
    def test_an_app_added_just_now(self):
        self.web.files["/p/new.apk"] = apk()
        url = self.web.base + "/p/new.apk"
        looks = []

        def news():
            looks.append(1)
            time.sleep(0.2)
            self.lists = {"fdroid": [], "addresses": [url]}
        self.assertEqual(self.get(url)[0], 404)
        self.store.news = news
        self.assertEqual(self.get(url)[0], 404)                   # not at every request
        self.store.news_at -= gac.NEWS
        self.assertEqual({a[0] for a in self.many(url)}, {200})
        self.assertEqual((len(looks), self.web.count("/p/")), (1, 1))

    def test_newest_release(self):
        self.lists = {"fdroid": [], "addresses": [], "releases": [
            {"repository": "studio/draw", "file": f"draw-{{version}}-{kind}.apk"} for kind in ("arm64", "arm")]}
        data = apk()
        url = self.release("v1.0-beta", data)
        self.assertEqual({(a[0], a[2]) for a in self.many(url)}, {(200, data)})
        self.assertEqual((self.web.count("/studio/draw/releases/latest"), self.web.count("/studio/draw/releases/download")), (1, 1))
        self.assertEqual(self.get(self.web.base + "/studio/draw/releases/latest")[0], 404)      # tablets ask GitHub that themselves
        self.assertEqual(self.get(url.replace("1.0", "9.9"))[0], 404)
        following = apk()
        newer = self.release("v1.1", following)
        self.store.news_at -= gac.NEWS
        self.assertEqual(self.get(newer)[0], 404)                 # GitHub was asked just now
        self.later(gac.PAUSE)
        self.store.news_at -= gac.NEWS
        self.assertEqual(self.get(newer)[2], following)
        self.assertEqual(self.web.count("/studio/draw/releases/latest"), 2)
        self.web.off = True
        self.later(gac.KEEP + 1)
        self.store.cleanup()
        self.assertEqual(self.get(newer)[2], following)           # without internet, and also after a day
        self.assertNotIn("studio/draw/releases", " ".join(self.log))
        self.assertEqual(len([name for name in os.listdir(self.dir + "/android") if ".json" not in name]), 2)  # the old one is gone

    def test_releases_that_are_none(self):
        self.lists = {"fdroid": [], "addresses": [], "releases": [{"repository": "studio/draw", "file": "draw-{version}-arm64.apk"}]}
        nightly = self.release("nightly-5", apk())
        for target in (None, self.web.base + "/studio/draw/releases", "https://example.org/studio/draw/releases/tag/nightly-5",
                       self.web.base + "/studio/draw/releases/tag/..%2f..", self.web.base + "/studio/draw/releases/latest"):
            if target:
                self.web.redirects["/studio/draw/releases/latest"] = target
            self.later(gac.PAUSE)
            self.store.news_at -= gac.NEWS
            self.assertEqual(self.get(nightly)[0], 404, target)
        moved = self.release("2.0", b"PK\x03\x04 moved", moved="studio/paint")
        self.web.redirects["/studio/draw/releases/latest"] = self.web.base + "/studio/paint/releases/latest"
        self.web.redirects["/studio/paint/releases/latest"] = self.web.base + "/studio/paint/releases/tag/2.0"
        self.later(gac.PAUSE)
        self.store.news_at -= gac.NEWS
        self.assertEqual(self.get(moved)[2], b"PK\x03\x04 moved")

    def test_a_large_file_holds_up_no_other(self):
        self.lists["releases"] = [{"repository": "studio/draw", "file": "draw-{version}-arm64.apk"}]
        self.web.files["/p/app.apk?key=geheim"] = apk()
        url = self.release("v1", apk())
        self.assertEqual(self.get(url)[0], 200)
        os.remove(self.dir + "/android/" + gac.id_of(url) + ".json")
        slow, wait = threading.Event(), gac.open_url
        self.addCleanup(slow.set)

        def open_url(address, headers):
            if address == url:
                slow.wait(20)
            return wait(address, headers)
        with mock.patch.object(gac, "open_url", open_url), mock.patch.object(gac, "WAIT", 0.1):
            connection = self.connection()
            connection.request("GET", "/android/" + gac.id_of(url))
            self.assertEqual(connection.getresponse().status, 503)            # the tablets hear that it is coming
            connection.close()
            self.assertEqual(self.get(self.fixed)[0], 200)
            slow.set()
            self.assertEqual(self.get(url)[0], 200)

    def test_asks_a_silent_publisher_once_a_minute(self):
        self.web.off = True
        for _ in range(5):
            self.assertEqual(self.get(self.fixed)[0], 502)
        self.assertEqual(self.web.count("/p/"), 1)

    def test_redirect_into_the_school(self):
        self.web.redirects["/p/app.apk?key=geheim"] = "https://192.168.1.1/admin"
        self.assertEqual(self.get(self.fixed)[0], 502)
        for url in ("http://example.org/a", "https://127.0.0.1/a", "https://192.168.1.5/a", "file:///etc/passwd"):
            with self.assertRaises(ValueError):
                CHECK_SOURCE_URL(url)

    def test_limits(self):
        self.web.files["/p/app.apk?key=geheim"] = apk()
        with mock.patch.object(ga, "APK_MAX", 2 ** 20):
            self.assertEqual(self.get(self.fixed)[0], 502)
        self.later(gac.PAUSE)
        with mock.patch.object(gc, "max_size_gib", lambda: 0):
            self.assertEqual(self.get(self.fixed)[0], 502)
        self.assertIsNone(gac.small_part(f"bytes=0-{gac.PART_MAX}"))
        self.assertIsNone(gac.small_part("bytes=5-1"))

    def test_logs_hold_no_address(self):
        self.get(self.fixed)
        self.later(gac.PAUSE)
        self.web.files["/p/app.apk?key=geheim"] = apk()
        self.web.off = True
        self.get(self.fixed)
        self.later(gac.PAUSE)
        self.web.off = False
        self.get(self.fixed)
        self.assertEqual(len(self.log), 4, self.log)              # the start and the three answers
        self.assertNotIn("geheim", " ".join(self.log))

    def test_old_versions_go(self):
        self.web.fdroid({5: ("2.0", apk())}, 5)
        self.web.files["/p/app.apk?key=geheim"] = apk()
        for url in (self.index(), self.build(5), self.fixed):
            self.get(url)
        self.web.fdroid({7: ("3.0", apk())}, 7)
        self.later(gac.FRESH + 1)
        for url in (self.index(), self.build(7)):
            self.assertEqual(self.get(url)[0], 200)
        names = lambda: {n.split(".")[0] for n in os.listdir(self.dir + "/android")}  # noqa: E731
        self.store.cleanup()
        self.assertIn(gac.id_of(self.build(5)), names())          # a tablet may still be loading it
        self.later(gac.KEEP + 1)
        self.store.cleanup()
        self.assertEqual(names(), {gac.id_of(u) for u in (self.index(), self.build(7), self.fixed)})
        self.lists = {"fdroid": [], "addresses": [self.fixed]}
        self.store.forget()
        self.store.cleanup()
        self.assertEqual(names(), {gac.id_of(self.fixed)})
        self.assertEqual(self.get(self.fixed)[0], 200)

    def apps(self):
        return [n for n in os.listdir(self.dir + "/android") if not n.endswith(".json")]

    def test_make_room(self):
        self.web.files["/p/app.apk?key=geheim"] = apk()
        self.get(self.fixed)
        with mock.patch.object(gc, "max_size_gib", lambda: 0):
            with self.assertRaises(ValueError):                   # nothing goes for what does not fit
                with gc.reserved_room(1):
                    pass
        self.assertEqual(len(self.apps()), 1)
        small = apk()
        self.web.files["/p/second.apk"] = small
        self.lists["addresses"].append(second := self.fixed.split("/p/")[0] + "/p/second.apk")
        self.store.forget()
        with mock.patch.object(gc, "max_size_gib", lambda: (len(small) + 2 ** 20) / 2 ** 30):
            self.assertEqual(self.get(second)[0], 200)            # the older one made room for it
        self.assertEqual([n.split(".")[0] for n in self.apps()], [gac.id_of(second)])
        self.assertTrue(os.path.isdir(self.dir + "/android"))
        self.assertEqual(self.get(self.fixed)[0], 200)            # loaded again

    def test_suggested(self):
        def answer(suggested, *versions):
            return json.dumps({"suggestedVersionCode": suggested,
                               "packages": [{"versionCode": c, "versionName": n} for c, n in versions]})
        self.assertEqual(gac.suggested(answer(11, (12, "2"), (11, "2"), (3, "1"))), [12, 11])
        self.assertEqual(gac.suggested(answer(10, (12, "2"), (9, "1"), (3, "0"))), [9, 3])
        for wrong in ("[]", "{}", "x", '{"suggestedVersionCode": 1, "packages": [5]}'):
            with self.assertRaises(ValueError):
                gac.suggested(wrong)

    def test_lists_of_the_school_server(self):
        path = self.dir + "/sources.json"
        certificate = self.dir + "/server.crt"
        with open(certificate, "w", encoding="ascii") as f:
            f.write("x")
        answers = [(200, json.dumps({"fdroid": ["org.a.b", "../x"], "addresses": []}).encode()), (403, b"{}"), (200, b"x")]
        pairing = {"kind": "server", "address": "a", "fingerprint": "b", "token": "t"}
        with mock.patch.object(gac, "SOURCES", path), mock.patch.object(gac.gs, "PAIRED_CERT", certificate), \
                mock.patch.object(gac.gs, "read_pairing", lambda: pairing), \
                mock.patch.object(gac.gs, "request", lambda *a, **k: (answers[0][0], {}, answers.pop(0)[1])), \
                mock.patch.object(gac.config, "load_applied", lambda _topic: None):
            for _ in range(3):
                gac.refresh_sources(self.log.append)
                self.assertEqual(gac.read_sources(), {"fdroid": ["org.a.b"], "addresses": [], "releases": []})
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)


NGINX = os.environ.get("GOLDFISH_NGINX") or shutil.which("nginx")


@unittest.skipUnless(NGINX, "no nginx")
class NginxTest(Checks):
    """The same through server/cache/nginx.conf, over HTTPS on port 47111."""
    port = gac.PORT

    def start(self):
        super().start()
        with mock.patch.object(gc.os, "chown"):
            gc.write_configs(os.path.join(REPO, "server", "cache"))
        with open(self.dir + "/state/nginx.conf", encoding="utf-8") as f:
            text = f.read()
        for old, new in (("/tmp/", self.dir + "/"), ("/var/cache/nginx/", self.dir + "/"), ("/tls/", self.dir + "/tls/"),
                         ("user nginx;", ""), ("access_log /dev/stdout", f"access_log {self.dir}/access.log"),
                         ("error_log stderr", f"error_log {self.dir}/error.log")):
            self.assertIn(old, text)
            text = text.replace(old, new)
        with open(self.dir + "/nginx.conf", "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(self.dir, 0o755)
        with mock.patch.object(gc, "CACHE_TLS", self.dir + "/tls"), \
                mock.patch.object(gc, "CACHE_CERT", self.dir + "/tls/cache.crt"), \
                mock.patch.object(gc, "CACHE_KEY", self.dir + "/tls/cache.key"), \
                mock.patch.object(gc, "own_names", lambda: ["DNS:r21-01.local", "IP:127.0.0.1"]):
            gc.ensure_cache_certificate()
            self.tls = gc.tls_context(gc.cache_certificate())
        command = [part.replace("DIR", self.dir) for part in shlex.split(NGINX)]
        process = subprocess.Popen([*command, "-c", self.dir + "/nginx.conf"], stderr=subprocess.PIPE)
        self.addCleanup(process.stderr.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.terminate)
        self.address = ("127.0.0.1", gc.CACHE_PORT)
        end = time.monotonic() + 60
        while True:
            try:
                connection = self.connection()
                connection.request("GET", "/status")
                self.assertEqual(connection.getresponse().read(), b"goldfish-cache\n")
                connection.close()
                return
            except (OSError, ssl.SSLError):
                if process.poll() is not None or time.monotonic() > end:
                    raise AssertionError(process.stderr.read().decode() if process.poll() is not None else "silent") from None
                time.sleep(0.05)

    def connection(self):
        return http.client.HTTPSConnection(*self.address, timeout=30, context=self.tls)

    def contents(self, headers, body):
        self.assertNotIn("X-Accel-Redirect", headers)
        return body

    def test_an_app_of_800_megabytes(self):
        """Three tablets at the same time: one download, the right contents, little memory."""
        import tracemalloc
        self.lists = {"fdroid": [], "addresses": [], "releases": [{"repository": "studio/draw", "file": "draw-{version}-arm64.apk"}]}
        data = Large()
        url, right, found = self.release("v1", data), data.sha256(), []

        def tablet():
            waited = 0
            while waited < 1200:
                connection = self.connection()
                connection.request("GET", "/android/" + gac.id_of(url))
                answer = connection.getresponse()
                digest, size = hashlib.sha256(), 0
                while piece := answer.read(2 ** 18):
                    digest.update(piece)
                    size += len(piece)
                connection.close()
                if answer.status != 503:
                    found.append((answer.status, size, digest.hexdigest()))
                    return
                waited += 1
                time.sleep(0.2)
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        with mock.patch.object(gac, "WAIT", 0.5):                             # they hear 503 in the middle of it
            tablets = [threading.Thread(target=tablet) for _ in range(3)]
            for one in tablets:
                one.start()
            for one in tablets:
                one.join()
        self.assertEqual(found, [(200, data.size, right)] * 3)
        self.assertEqual(self.web.count("/studio/draw/releases/download"), 1)
        self.assertLess(tracemalloc.get_traced_memory()[1], 40 * 2 ** 20)      # the peak, with publisher and tablets
        self.assertLess(data.size, ga.APK_MAX)

    def test_going_on_after_a_break(self):
        """The rest of the same file, but never a part of another one: then the whole."""
        data = self.web.files["/p/app.apk?key=geheim"] = apk()
        mark = self.get(self.fixed)[1]["ETag"]
        status, headers, body = self.get(self.fixed, Range="bytes=1000-", If_Range=mark)
        self.assertEqual((status, headers["Content-Range"], body == data[1000:]), (206, f"bytes 1000-{len(data) - 1}/{len(data)}", True))
        status, _headers, body = self.get(self.fixed, Range="bytes=1000-", If_Range='"another"')
        self.assertEqual((status, body == data), (200, True))

    def test_nginx_sends_parts_of_a_kept_file(self):
        data = self.web.files["/p/app.apk?key=geheim"] = apk()
        self.get(self.fixed)
        status, headers, body = self.get(self.fixed, Range="bytes=1000-1999")
        self.assertEqual((status, body), (206, data[1000:2000]))
        self.assertEqual(headers["Content-Range"], f"bytes 1000-1999/{len(data)}")
        self.assertEqual(len(headers.get_all("ETag")), 1)
        with open(self.dir + "/access.log", encoding="utf-8") as f:
            self.assertNotIn("geheim", f.read())
        connection = self.connection()
        connection.request("POST", "/android/" + gac.id_of(self.fixed), body=b"x")
        self.assertEqual(connection.getresponse().status, 403)
        connection.close()


del Base, Checks

if __name__ == "__main__":
    unittest.main()
