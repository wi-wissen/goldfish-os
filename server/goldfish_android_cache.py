"""The apps of the Android tablets on a cache ("Updates zwischenspeichern"):
F-Droid's files for the listed apps, the fixed addresses of android.json
and Guppy's own updates, each loaded once. Design: docs/ANDROID-APPS.md.

On port 47111, through nginx (server/cache/nginx.conf):

    GET /android/ID     ID: the SHA-256 (hex) of the address

A device cannot name an address, only the ID of one. This module derives
the allowed addresses itself:

    https://f-droid.org/api/v1/packages/PACKAGE      for each listed app
    https://f-droid.org/repo/PACKAGE_CODE.apk        for the versions that
                                                     answer suggests
    the fixed addresses of android.json
    https://github.com/OWNER/NAME/releases/download/TAG/FILE
                                                     of the newest release, for apps
                                                     of the standard list
    GUPPY/stable.json, GUPPY/testing.json and the APKs they name

The lists come from the school server (GET /v1/android/sources; a cache that
is the school server reads its own). Answers: 200 and 206 with the
publisher's ETag, 304, 404 (not allowed, or the publisher has no such
file), 502 (the publisher does not answer and nothing is kept), 503 with
Retry-After while the file is still being loaded. The kept file goes out
through nginx (X-Accel-Redirect).

A Range request of a few megabytes for an APK that is not here loads only
that part: a tablet reads the table of contents of builds for other
processors, and those must not be loaded as a whole.

Files in /var/cache/goldfish-server/android/: ID.json (what is known),
ID.HASH (the contents), ID.part.HASH (a part, its position in the first line).
Addresses are never logged: they may hold a secret.
"""

import contextlib
import hashlib
import json
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.parse

import goldfish_android as ga
import goldfish_cache as gc
import goldfish_config as config
import goldfish_server as gs

PORT = 47114                            # behind nginx, 127.0.0.1 only
FDROID = "https://f-droid.org"
GUPPY = "https://guppy.wi7.net/app"
GITHUB = "https://github.com"
CHANNELS = ("stable", "testing")
SOURCES = gc.CACHE_STATE + "/android-sources.json"

FRESH = 600                             # seconds until a changeable address is asked again
FRESH_UNMARKED = 86400                  # the same for an APK without ETag and date
NEWS = 20                               # seconds between two looks at the lists for an unknown ID
GONE = 600                              # seconds a 404 of the publisher counts
PAUSE = 60                              # seconds after a failure until the publisher is asked again
KEEP = 86400                            # seconds an address nobody names any more is kept
WAIT = 20                               # seconds a request waits before it hears 503
TIMEOUT = 20                            # seconds the publisher may be silent
SLOWEST = 3600                          # seconds a download may take
TEXT_MAX = 4 * 2 ** 20
PART_MAX = 9 * 2 ** 20                  # Guppy reads at most 8 MiB of a table of contents
DOWNLOADS = 4                           # APKs at the same time
CANDIDATES = 8                          # builds of one version, as Guppy
HOPS = 3                                # a project at GitHub may have been renamed, as Guppy
TAG = re.compile(r"[0-9A-Za-z][0-9A-Za-z._-]{0,63}")


def id_of(url):
    return hashlib.sha256(url.encode()).hexdigest()


def guppy_updates():
    """Where Guppy's updates lie: GUPPY_UPDATES of school.env, for a school
    with a Guppy of its own."""
    try:
        with open("/usr/share/goldfish/school.env", encoding="utf-8") as f:
            for line in f:
                if line.startswith("GUPPY_UPDATES="):
                    return line.split("=", 1)[1].strip().strip('"').rstrip("/") or GUPPY
    except OSError:
        pass
    return GUPPY


def suggested(raw):
    """The version codes of F-Droid's answer that belong to the suggested
    version, the newest first (as Guppy, FDroid.parse). Raises ValueError."""
    try:
        data = json.loads(raw)
        wanted = int(data["suggestedVersionCode"])
        versions = [(int(p["versionCode"]), p.get("versionName", "")) for p in data["packages"]]
    except (KeyError, TypeError) as error:
        raise ValueError("not F-Droid's answer") from error
    names = [name for code, name in versions if code == wanted]
    codes = {code for code, name in versions if names and name == names[0]} or \
        {code for code, _name in versions if code <= wanted}
    return sorted(codes, reverse=True)[:CANDIDATES]


def release(raw):
    """(address, SHA-256) of the APK in stable.json. Raises ValueError."""
    data = json.loads(raw)
    try:
        url, digest = data["url"], data["sha256"].lower()
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("not Guppy's answer") from error
    if not isinstance(url, str) or not ga.is_address(url) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("not Guppy's answer")
    return url, digest


def newest_release(repository):
    """{"repository", "tag"} of the newest release at GitHub, as Guppy's
    GitHubReleases finds it: without the API, which allows few questions, by
    where the page "releases/latest" leads. Raises Gone if there is no proper
    release, OSError or ValueError."""
    page = f"{GITHUB}/{repository}/releases/latest"
    for _hop in range(HOPS):
        target = leads_to(page)
        if not target.startswith(GITHUB + "/"):
            raise Gone()
        parts = target[len(GITHUB) + 1:].split("/")
        if len(parts) == 5 and parts[2:4] == ["releases", "tag"]:
            if not TAG.fullmatch(parts[4]) or "nightly" in parts[4].lower():
                raise Gone()
            return {"repository": "/".join(parts[:2]), "tag": parts[4]}
        if len(parts) != 4 or parts[2:] != ["releases", "latest"]:
            raise Gone()                    # the empty list of releases
        page = target
    raise Gone()


def release_file(raw, file):
    """The address of FILE in the release newest_release() found, letter for
    letter the one Guppy asks for. Raises ValueError."""
    data = json.loads(raw)
    tag = data["tag"]
    return f"{GITHUB}/{data['repository']}/releases/download/{tag}/{file.replace('{version}', tag.removeprefix('v'))}"


class Entry:
    """One allowed address. "kind": "fdroid" and "channel" are answers that
    name further addresses, "fixed" is an APK that may change, "build" one
    that never does. "release" is the page of the newest release at GitHub:
    it names further addresses too, but the tablets ask it themselves."""

    def __init__(self, kind, url, title, sha256=None):
        self.kind, self.url, self.title, self.sha256 = kind, url, title, sha256

    @property
    def text(self):
        return self.kind in ("fdroid", "channel")


class Gone(Exception):
    """The publisher has no such file."""


class Job:
    """One download; everybody who wants the same waits for it."""

    def __init__(self):
        self.done, self.error = threading.Event(), None


class Answer:
    def __init__(self, status, headers=None, body=b""):
        self.status, self.headers, self.body = status, headers or {}, body


class Store:
    """What is kept. SOURCES() reads the lists, NEWS() asks the school server for
    them: an ID nobody knows may belong to an app that was added just now, and
    then a room full of tablets asks for it."""

    def __init__(self, directory=None, sources=None, guppy=None, log=print, news=None):
        self.directory = directory or gc.ANDROID_DATA
        self.sources = sources or read_sources
        self.guppy = guppy or guppy_updates()
        self.log = log
        self.lock = threading.Lock()
        self.jobs, self.failed, self.gone = {}, {}, {}
        self.slots = threading.BoundedSemaphore(DOWNLOADS)
        self.known, self.known_at = None, 0
        self.news, self.news_at, self.news_lock = news or (lambda: None), -NEWS, threading.Lock()
        os.makedirs(self.directory, mode=0o755, exist_ok=True)

    # --- What is allowed

    def allowed(self):
        """{ID: Entry}, from the lists and the kept answers."""
        with self.lock:
            if self.known is not None and time.monotonic() - self.known_at < PAUSE:
                return self.known
        sources, entries = self.sources(), {}

        def add(entry):
            entries[id_of(entry.url)] = entry
        for package in sources["fdroid"]:
            answer = Entry("fdroid", f"{FDROID}/api/v1/packages/{package}", package)
            add(answer)
            for code in self.named(answer, suggested):
                add(Entry("build", f"{FDROID}/repo/{package}_{code}.apk", f"{package} {code}"))
        for channel in CHANNELS:
            answer = Entry("channel", f"{self.guppy}/{channel}.json", f"Guppy {channel}")
            add(answer)
            for url, digest in self.named(answer, lambda raw: [release(raw)]):
                add(Entry("build", url, "Guppy", digest))
        for item in sources.get("releases", []):
            page = Entry("release", f"{GITHUB}/{item['repository']}/releases/latest", item["repository"])
            add(page)
            for url in self.named(page, lambda raw, file=item["file"]: [release_file(raw, file)]):
                add(Entry("build", url, f"{item['repository']} {url.split('/')[-2]}"))
        for url in sources["addresses"]:
            add(Entry("fixed", url, "an app from " + (urllib.parse.urlsplit(url).hostname or "?")))
        with self.lock:
            self.known, self.known_at = entries, time.monotonic()
        return entries

    def entry(self, key):
        """The Entry of an ID, or None. Everybody who asks meanwhile waits
        for the same look at the lists."""
        entry = self.allowed().get(key)
        if entry is None:
            with self.news_lock:
                if time.monotonic() - self.news_at >= NEWS:
                    self.news()
                    self.forget()
                    if key not in self.allowed():
                        self.look_for_releases()
                    self.news_at = time.monotonic()
            entry = self.allowed().get(key)
        return entry

    def look_for_releases(self):
        """A tablet asks for a file nobody knows here: perhaps of a release
        that is new. The page before stays if GitHub does not answer."""
        for key, entry in self.allowed().items():
            meta = self.meta(key) if entry.kind == "release" else None
            if entry.kind != "release" or meta and 0 <= time.time() - meta["checked"] < PAUSE or \
                    self.recent(self.failed, key, PAUSE) or self.recent(self.gone, key, GONE):
                continue
            try:
                raw = json.dumps(newest_release(entry.title), sort_keys=True).encode()
                digest = hashlib.sha256(raw).hexdigest()
                name = f"{key}.{digest[:16]}"
                gc.write_text(self.path(name), raw.decode())
                write_json(self.path(key + ".json"), {"file": name, "size": len(raw), "sha256": digest, "checked": time.time()})
            except (Gone, OSError, ValueError) as error:
                self.failure(key, entry, error)
        self.forget()

    def named(self, entry, read):
        meta = self.meta(id_of(entry.url))
        if meta is None:
            return []
        try:
            with open(self.path(meta["file"]), "rb") as f:
                return read(f.read(TEXT_MAX))
        except (OSError, ValueError, KeyError, TypeError):
            return []

    def forget(self):
        with self.lock:
            self.known = None

    # --- What is kept

    def path(self, name):
        return os.path.join(self.directory, name)

    def meta(self, key):
        data = gc.read_json(self.path(key + ".json"))
        return data if isinstance(data, dict) and os.path.isfile(self.path(str(data.get("file")))) else None

    def fresh(self, entry, meta):
        if entry.kind == "build":
            return entry.sha256 in (None, meta["sha256"])
        limit = FRESH if entry.text or meta.get("etag") or meta.get("modified") else FRESH_UNMARKED
        return 0 <= time.time() - meta["checked"] < limit

    # --- Loading

    def ensure(self, key, load):
        """Runs LOAD once for everybody who asks for KEY at the same time.
        None if it is still running after WAIT seconds, else the Job."""
        with self.lock:
            job = self.jobs.get(key)
            if job is None:
                job = self.jobs[key] = Job()

                def run():
                    try:
                        load()
                    except Exception as error:  # noqa: BLE001 - the waiting requests must hear of it
                        job.error = error
                    finally:
                        with self.lock:
                            self.jobs.pop(key, None)
                        job.done.set()
                threading.Thread(target=run, daemon=True).start()
        return job if job.done.wait(WAIT) else None

    def failure(self, key, entry, error):
        with self.lock:
            if isinstance(error, Gone):
                self.gone[key] = time.monotonic()
            else:
                self.failed[key] = time.monotonic()
        # An address can be part of an error's text: name its kind only.
        reason = "the publisher has no such file" if isinstance(error, Gone) else \
            f"{type(error).__name__} {getattr(error, 'code', '')}".strip()
        self.log(f"Tablets: {entry.title} not loaded ({reason}).")

    def recent(self, table, key, seconds):
        with self.lock:
            moment = table.get(key)
            if moment is not None and time.monotonic() - moment >= seconds:
                del table[key]
                moment = None
        return moment is not None

    def load(self, key, entry):
        """Fetches the whole file, or hears that it has not changed."""
        meta, headers = self.meta(key), {}
        if meta and self.fresh(entry, meta):
            return                          # another request loaded it since this one looked
        if meta and not entry.sha256:
            if meta.get("etag"):
                headers["If-None-Match"] = meta["etag"]
            if meta.get("modified"):
                headers["If-Modified-Since"] = meta["modified"]
        if entry.text:
            return self.receive(key, entry, meta, headers)
        with self.slots:
            return self.receive(key, entry, meta, headers)

    def receive(self, key, entry, meta, headers):
        temporary = self.path(f".fetch-{key[:16]}-{threading.get_ident()}")
        try:
            response = open_url(entry.url, headers)
            if response is None:
                write_json(self.path(key + ".json"), {**meta, "checked": time.time()})
                return
            limit, started = TEXT_MAX if entry.text else ga.APK_MAX, time.monotonic()
            with response, contextlib.ExitStack() as stack, open(temporary, "wb") as f:
                announced = response.headers.get("Content-Length", "")
                announced = int(announced) if announced.isdigit() else None
                if announced is not None and announced > limit:
                    raise ValueError("too large")
                if not entry.text:
                    stack.enter_context(gc.reserved_room(announced or limit))
                digest, received = hashlib.sha256(), 0
                while True:
                    chunk = response.read(2 ** 20)
                    if not chunk:
                        break
                    received += len(chunk)
                    if received > limit or time.monotonic() - started > SLOWEST:
                        raise ValueError("too large or too slow")
                    if received == len(chunk) and not entry.text and not chunk.startswith(b"PK\x03\x04"):
                        raise ValueError("no APK")   # for example the page of a web filter
                    digest.update(chunk)
                    f.write(chunk)
                etag, modified = response.headers.get("ETag", ""), response.headers.get("Last-Modified", "")
            if not received or announced not in (None, received):
                raise ValueError("incomplete")
            digest = digest.hexdigest()
            if entry.sha256 not in (None, digest):
                raise ValueError("wrong SHA-256")
            if entry.text:
                with open(temporary, "rb") as f:
                    (suggested if entry.kind == "fdroid" else release)(f.read())
            name = f"{key}.{digest[:16]}"
            if entry.text:
                os.chmod(temporary, 0o644)
                os.replace(temporary, self.path(name))
            else:
                gc.keep_download(temporary, self.path(name), self.log)
            write_json(self.path(key + ".json"), {
                "file": name, "size": received, "sha256": digest, "checked": time.time(),
                "etag": etag if re.fullmatch(r'(W/)?"[\x21\x23-\x7e]{0,200}"', etag) else "",
                "modified": modified if re.fullmatch(r"[A-Za-z0-9,: +-]{10,60}", modified) else ""})
            if entry.text:
                self.forget()               # it may name other files now
            else:
                self.log(f"Tablets: {entry.title} loaded, {received} bytes.")
        except Gone:
            for name in (key + ".json", meta["file"] if meta else None):
                if name:
                    remove(self.path(name))
            raise
        finally:
            remove(temporary)

    def load_part(self, key, entry, header, name):
        response = open_url(entry.url, {"Range": header})
        with response:
            place = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
            if response.status != 206 or not place:
                raise ValueError("no parts")
            body = response.read(PART_MAX + 1)
        first, last, _total = map(int, place.groups())
        if len(body) != last - first + 1 or len(body) > PART_MAX:
            raise ValueError("incomplete")
        temporary = self.path(f".fetch-{key[:16]}-{threading.get_ident()}")
        try:
            with open(temporary, "wb") as f:
                f.write(place.group(0).encode() + b"\n" + body)
            os.replace(temporary, self.path(name))
        finally:
            remove(temporary)

    # --- Answering

    def answer(self, key, asked_range="", asked_etag=""):
        entry = self.entry(key)
        if entry is None or entry.kind == "release" or self.recent(self.gone, key, GONE):
            return Answer(404)
        meta = self.meta(key)
        if meta is None and entry.kind == "build":
            part = small_part(asked_range)
            if part:
                return self.answer_part(key, entry, part)
        if (meta is None or not self.fresh(entry, meta)) and not self.recent(self.failed, key, PAUSE):
            job = self.ensure(key, lambda: self.load_and_note(key, entry))
            if job is None:
                return Answer(503, {"Retry-After": "5"})
            if isinstance(job.error, Gone):
                return Answer(404)
            meta = self.meta(key)
        if meta is None or (entry.sha256 not in (None, meta["sha256"])):
            return Answer(502)
        self.used(meta["file"])
        etag = meta.get("etag") or f'"sha256-{meta["sha256"][:32]}"'
        headers = {"ETag": etag, "Content-Type": "application/json" if entry.text else
                   "application/vnd.android.package-archive"}
        if etag in [t.strip() for t in asked_etag.split(",")]:
            return Answer(304, headers)
        return Answer(200, {**headers, "X-Accel-Redirect": "/android-files/" + meta["file"]})

    def load_and_note(self, key, entry):
        try:
            self.load(key, entry)
        except Exception as error:
            self.failure(key, entry, error)
            raise

    def answer_part(self, key, entry, part):
        name = f"{key}.part.{hashlib.sha256(part.encode()).hexdigest()[:16]}"

        def load():
            if os.path.isfile(self.path(name)):
                return                      # as in load()
            try:
                self.load_part(key, entry, part, name)
            except Exception as error:
                self.failure(key, entry, error)
                raise
        if not os.path.isfile(self.path(name)):
            if self.recent(self.failed, key, PAUSE):
                return Answer(502)
            job = self.ensure(name, load)
            if job is None:
                return Answer(503, {"Retry-After": "5"})
            if job.error is not None:
                return Answer(404 if isinstance(job.error, Gone) else 502)
        with open(self.path(name), "rb") as f:
            place, body = f.readline().decode().strip(), f.read()
        self.used(name)
        return Answer(206, {"Content-Range": place, "Content-Type": "application/octet-stream"}, body)

    def used(self, name):
        try:
            os.utime(self.path(name))       # what was not used for the longest time goes first
        except OSError:
            pass

    # --- Cleaning up

    def cleanup(self):
        """Removes what no list and no answer names any more (a day after
        its last use), and the files of an address before the kept one."""
        entries, now = self.allowed(), time.time()
        current = {self.meta(key)["file"] for key in entries if self.meta(key)}
        for name in os.listdir(self.directory):
            path = self.path(name)
            try:
                age = now - os.stat(path).st_mtime
            except OSError:
                continue
            key = name.split(".")[0]
            if name.startswith(".fetch-"):
                old = age > 2 * SLOWEST
            elif key in entries:
                old = age > KEEP and not name.endswith(".json") and name not in current and ".part." not in name
            else:
                old = age > KEEP
            if old:
                remove(path)


def small_part(header):
    """The Range header in one spelling if it asks for one small part, else None."""
    match = re.fullmatch(r"bytes=(\d{0,12})-(\d{1,12})", (header or "").strip())
    if not match:
        return None
    first, last = match.groups()
    size = int(last) - int(first) + 1 if first else int(last)
    return f"bytes={int(first) if first else ''}-{int(last)}" if 0 < size <= PART_MAX else None


def open_url(url, headers):
    """The publisher's answer; None for 304. Every step of a redirect must be
    https and a public host. Raises Gone, OSError or ValueError."""
    import ssl
    import urllib.request

    class Redirects(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            gc.check_source_url(newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    gc.check_source_url(url)
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ssl.create_default_context()), Redirects())
    request = urllib.request.Request(url, headers={"User-Agent": "goldfish-os", "Accept-Encoding": "identity",
                                                   **headers})
    try:
        return opener.open(request, timeout=TIMEOUT)
    except urllib.error.HTTPError as error:
        error.close()
        if error.code == 304 and ("If-None-Match" in headers or "If-Modified-Since" in headers):
            return None
        if error.code in (404, 410):
            raise Gone() from None
        raise


def leads_to(url):
    """Where the page URL leads, without going there. Raises Gone, OSError or
    ValueError."""
    import ssl
    import urllib.request

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_):
            return None                     # then it is an HTTPError

    gc.check_source_url(url)
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl.create_default_context()), Stay())
    try:
        opener.open(urllib.request.Request(url, headers={"User-Agent": "goldfish-os"}, method="HEAD"), timeout=TIMEOUT).close()
    except urllib.error.HTTPError as error:
        target = error.headers.get("Location", "")
        error.close()
        if error.code in (301, 302, 303, 307, 308) and target:
            return urllib.parse.urljoin(url, target)
        if error.code in (404, 410):
            raise Gone() from None
        raise
    raise Gone()                            # a page that leads nowhere is no release


def write_json(path, data):
    gc.write_text(path, json.dumps(data) + "\n")


def remove(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


# --- The lists ----------------------------------------------------------------------------------

def read_sources():
    """What this cache may load: from its own lists if it is the school
    server, else what the school server sent."""
    here = config.effective_roles(config.load_applied("device"), config.load_applied("server"))
    return ga.sources() if here["server"] else ga.clean_sources(gc.read_json(SOURCES))


def refresh_sources(log=print):
    """Asks the paired school server for the lists. The kept ones stay
    while it does not answer."""
    pairing = gs.read_pairing()
    if not pairing or pairing.get("kind") != "server":
        return
    try:
        with open(gs.PAIRED_CERT, encoding="ascii") as f:
            certificate = f.read()
        status, _headers, raw = gs.request(pairing["address"], pairing["fingerprint"], certificate, "GET",
                                           "/v1/android/sources", token=pairing["token"])
        if status == 200:
            data = ga.clean_sources(json.loads(raw))
            if data != gc.read_json(SOURCES):
                write_private(SOURCES, data)
                log(f"Tablets: {len(data['fdroid'])} apps from F-Droid, {len(data['addresses'])} fixed addresses, "
                    f"{len(data['releases'])} files of releases.")
    except (OSError, ValueError, KeyError, gs.ServerError) as error:
        log(f"Tablets: the school server's lists were not read ({type(error).__name__}).")


def write_private(path, data):
    config.write_file(path, data, 0o600)    # an address may hold a secret


# --- The service --------------------------------------------------------------------------------

def start(log=print, store=None):
    """The answers behind nginx's /android/, in a thread of goldfish-server."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    store = store or Store(log=log, news=lambda: refresh_sources(log))

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            match = re.fullmatch(r"/android/([0-9a-f]{64})", self.path)
            try:
                answer = store.answer(match.group(1), self.headers.get("Range", ""),
                                      self.headers.get("If-None-Match", "")) if match else Answer(404)
            except OSError as error:        # for example a full disk
                log(f"Tablets: {type(error).__name__} {error.errno}")
                answer = Answer(502)
            self.send_response(answer.status)
            for name, value in answer.headers.items():
                self.send_header(name, value)
            if answer.status != 304:
                self.send_header("Content-Length", str(len(answer.body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(answer.body)

        do_HEAD = do_GET

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        request_queue_size = 256            # rooms full of tablets that were switched on together

        def handle_error(self, request, client_address):
            pass                            # nginx closed the connection

    server = Server(("127.0.0.1", PORT), Handler)
    server.store = store
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log(f"Apps for tablets on 127.0.0.1:{server.server_address[1]}.")
    return server
