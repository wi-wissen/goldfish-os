"""The apps of the Android tablets (Guppy) on the school server: android.json
for the whole school, and the APKs the school uploads itself.
Design: docs/ANDROID-APPS.md. The cached downloads are in
goldfish_android_cache.py.

    android.json              /var/lib/goldfish-server/android.json, root only,
        as Guppy reads it
    uploaded APKs             /var/lib/goldfish-server/android/PACKAGE.apk
        and index.json: {PACKAGE: {"version_code", "version_name",
        "signers", "size", "sha256"}}

The protocol (port 47110, paired devices with their token):

    GET /v1/settings                  "files" holds "android"
                                      (goldfish-server)
    GET /v1/android/apps              {"apps": [{"package", "version_code",
                                      "version_name", "size", "sha256"}]}
    GET /v1/android/apps/PACKAGE.apk  the file; ETag and Range
    GET /v1/android/sources           {"fdroid": [PACKAGE], "addresses":
                                      [URL], "releases": [{"repository",
                                      "file"}]}: what a cache may load; only
                                      for caches that announced themselves

A tablet trusts none of this blindly: Android verifies the signature of an
APK, and the tablet compares its signer with android.json. The checks here
catch mistakes early, at the upload.

Fixed addresses may hold a secret in their query: they never go to a log.
"""

import hashlib
import json
import os
import re
import struct
import tempfile
import urllib.parse
import zipfile

import goldfish_config as config
import goldfish_server as gs

STORE = gs.STATE_DIR + "/android.json"
APPS = gs.STATE_DIR + "/android"
FILE = "android.json"
JSON_LIMIT = 256 * 1024                 # as Guppy
APK_MAX = 2 ** 30                       # bytes, as Guppy
UNPACKED_MAX = 2 * APK_MAX              # an app in several parts
ENTRIES_IN_FILE, PARTS_MAX = 5000, 500  # as Guppy
CACHE_STATE = gs.STATE_DIR + "/cache"

OWN_PACKAGE = "io.github.wi_wissen.goldfish"
PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+")
PACKAGE_MAX = 223
# The standard list of Guppy (apps/StandardApps.kt there): what a tablet gets where android.json has no "apps".
STANDARD_APPS = {"browser": "com.brave.browser", "documents": "org.fossify.documents", "notes": "org.fossify.notes",
                 "camera": "org.fossify.camera", "gallery": "org.fossify.gallery", "calculator": "org.fossify.math",
                 "clock": "org.fossify.clock", "calendar": "org.fossify.calendar", "music": "org.fossify.musicplayer",
                 "youtube": "com.github.libretube", "localsend": "org.localsend.localsend_app",
                 "animation": "io.github.artcraftandroid.tooncraft", "painting": "io.github.artcraftandroid.procraft",
                 "video-studio": "io.github.artcraftandroid.capcraft"}
# What a school can have on top of it: "extra" names them.
EXTRA_APPS = {"music-studio": "dev.daijro.honeydew"}
# Those in neither of the next two come from F-Droid. Brave has a file for each kind of processor.
STANDARD_ADDRESSES = {"browser": ["https://github.com/brave/brave-browser/releases/latest/download/" + name
                                  for name in ("Bravearm64Universal.apk", "BraveMonoarm.apk")]}
# An app whose files carry the version in their name: the newest release at GitHub (GitHubReleases.kt in Guppy).
STANDARD_RELEASES = {
    "animation": [("bearcraft-studios/tooncraft", f"tooncraft-{{version}}-android-{kind}.apk") for kind in ("arm64", "legacy-armeabi-v7a")],
    "painting": [("bearcraft-studios/procraft", f"procraft-{{version}}-android-{kind}.apk") for kind in ("arm64", "legacy-armeabi-v7a")],
    "video-studio": [("bearcraft-studios/capcraft-android", "capcraft-android-{version}.apk")],                          # only 64 bits
    "music-studio": [("daijro/honeydew", "honeydew-android-{version}-arm.apk")]}         # 800 MB with its sounds
REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")
RELEASE_FILE = re.compile(r"[A-Za-z0-9._-]*\{version\}[A-Za-z0-9._-]*\.apk")
FINGERPRINT = re.compile(r"[0-9A-Fa-f]{64}|([0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}")
HOST = re.compile(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?")
WEBSITE = re.compile(r"([A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?")
SETTINGS_MAX, NAME_MAX, TEXT_MAX, LIST_MAX = 100, 200, 10000, 1000
ACCOUNT = re.compile(r"[0-9]{10,30}")
DOCK_MAX, PAGES_MAX, ENTRIES_MAX, ITEMS_MAX, SETS_MAX, ITEM_NAME_MAX = 4, 20, 200, 200, 100, 40  # the start screen


# --- The check of android.json: the rules and texts of Guppy (android/config) --------------

def is_address(text):
    """An https address without user name, fragment and white space."""
    if any(ch.isspace() for ch in text) or not text.startswith("https://") or "#" in text:
        return False
    try:
        parts = urllib.parse.urlsplit(text)
        host, _port = parts.hostname, parts.port
    except ValueError:
        return False
    return bool(host) and "@" not in parts.netloc and (":" in host or bool(HOST.fullmatch(host)))


def shown(value):
    """A value for a message: short, and an address without its query and
    user name."""
    text = re.sub(r"([?#]).+", r"\1…", re.sub(r"(//|^)[^/]*@", r"\1…@", value))
    return text if len(text) <= 100 else text[:100] + "…"


def _package(c, path, name, seen):
    if len(name) > PACKAGE_MAX or not PACKAGE.fullmatch(name):
        c.add(path, f"\"{shown(name)}\" is not the package name of an Android app (for example org.example.app).",
              f"\"{shown(name)}\" ist kein Paketname einer Android-App (zum Beispiel org.example.app).")
        return False
    if name in seen:
        c.add(path, f"the app \"{name}\" is listed twice.", f"die App \"{name}\" steht doppelt in der Liste.")
        return False
    seen.add(name)
    return True


def _length(text):
    """As Java counts: a character outside of the first plane is two."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _settings(c, path, settings, package):
    """What Android hands to an app as its managed settings. The names are
    the app's own. A value may be private to the school: no message holds one."""
    if package.startswith("com.android.") and package != "com.android.chrome":
        c.add(path, "\"settings\" are for apps of the school, not for parts of Android.",
              "\"settings\" sind für Apps der Schule, nicht für Teile von Android.")
    if len(settings) > SETTINGS_MAX:
        c.add(path, f"an app can have at most {SETTINGS_MAX} settings.",
              f"eine App kann höchstens {SETTINGS_MAX} Einstellungen haben.")
    for key, value in settings.items():
        where, name = path + (key,), key if len(key) <= 100 else key[:100] + "…"
        texts = []
        if isinstance(value, list):
            texts = [item for index, item in enumerate(value) if c.is_type(where + (index,), item, str)]
        elif isinstance(value, str):
            texts = [value]
        elif not isinstance(value, bool) and not (isinstance(value, int) and -2 ** 31 <= value < 2 ** 31):
            c.add(where, f"\"{name}\" must be true, false, a whole number, a text or a list of texts.",
                  f"\"{name}\" muss true, false, eine ganze Zahl, ein Text oder eine Liste von Texten sein.")
        if not 1 <= _length(key) <= NAME_MAX or len(texts) > LIST_MAX or any(_length(t) > TEXT_MAX for t in texts):
            c.add(where, f"\"{name}\" is too long: at most {NAME_MAX} characters for the name, {TEXT_MAX} for a text "
                         f"and {LIST_MAX} entries in a list.",
                  f"\"{name}\" ist zu lang: höchstens {NAME_MAX} Zeichen für den Namen, {TEXT_MAX} für einen Text "
                  f"und {LIST_MAX} Einträge in einer Liste.")


def _app(c, path, app, seen):
    if not c.is_type(path, app, dict):
        return
    c.keys(path, app, ("package", "source", "signer", "settings", "notifications"), ("package", "source"))
    name = c.text(path, app, "package")
    if name is not None and _package(c, path + ("package",), name, seen) and name == OWN_PACKAGE:
        c.add(path + ("package",), "Guppy updates itself; leave it out of the list.",
              "Guppy aktualisiert sich selbst und gehört nicht in die Liste.")
    source = c.text(path, app, "source")
    known = source in ("fdroid", "server") or (source is not None and is_address(source))
    if source is not None and not known:
        c.add(path + ("source",),
              f"\"{shown(source)}\" is not \"fdroid\", \"server\" or an https:// address without a user name and "
              "without #.",
              f"\"{shown(source)}\" ist nicht \"fdroid\", \"server\" oder eine https://-Adresse ohne "
              "Benutzernamen und ohne #.")
    signer = c.text(path, app, "signer")
    if signer is not None and not FINGERPRINT.fullmatch(signer):
        c.add(path + ("signer",),
              "\"signer\" is the SHA-256 fingerprint of the signing certificate: 64 digits 0-9 and a-f, with or "
              "without colons.",
              "\"signer\" ist der SHA-256-Fingerabdruck des Signaturzertifikats: 64 Zeichen 0-9 und a-f, mit oder "
              "ohne Doppelpunkte.")
    if "signer" not in app and known and source != "fdroid":
        c.add(path, "\"signer\" is missing (only apps from \"fdroid\" do without it).",
              "\"signer\" fehlt (nur Apps von \"fdroid\" brauchen es nicht).")
    if "settings" in app and c.is_type(path + ("settings",), app["settings"], dict):
        _settings(c, path + ("settings",), app["settings"], name or "")
    if "notifications" in app:
        c.is_type(path + ("notifications",), app["notifications"], bool)


def _website_key(url):
    """The same for two ways to write one address ("https://Anton.app:443",
    "https://anton.app/"), as Guppy compares them; None for no http(s)
    address without a user name."""
    if any(ch.isspace() for ch in url) or not url.startswith(("https://", "http://")):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        host, _port = parts.hostname, parts.port
    except ValueError:
        return None
    if not host or "@" in parts.netloc:
        return None
    server = parts.netloc.lower().removesuffix(":443" if parts.scheme == "https" else ":80").removesuffix(":")
    rest = url[len(parts.scheme) + 3 + len(parts.netloc):]
    return f"{parts.scheme}://{server}{'' if rest.startswith('/') else '/'}{rest}"


def _website(c, path, url, seen):
    key = _website_key(url)
    if key is None:
        c.add(path, f"\"{shown(url)}\" is not an http:// or https:// address without a user name.",
              f"\"{shown(url)}\" ist keine http://- oder https://-Adresse ohne Benutzernamen.")
    elif key in seen:
        c.add(path, f"\"{shown(url)}\" is listed twice.", f"\"{shown(url)}\" steht doppelt in der Liste.")
    seen.add(key)


def _one_of_two(c, path, obj, key, first, second):
    value = c.text(path, obj, key)
    if value is not None and value not in (first, second):
        c.add(path + (key,), f"\"{key}\" is \"{first}\" or \"{second}\", not \"{shown(value)}\".",
              f"\"{key}\" ist \"{first}\" oder \"{second}\", nicht \"{shown(value)}\".")
    return value


def _web_app(c, path, app, seen):
    if not c.is_type(path, app, dict):
        return
    c.keys(path, app, ("url", "name", "hosts", "open"), ("url",))
    url = c.text(path, app, "url")
    if url is not None:
        _website(c, path + ("url",), url, seen)
    c.text(path, app, "name")
    hosts = app.get("hosts", [])
    if c.is_type(path + ("hosts",), hosts, list):
        for index, host in enumerate(hosts):
            where = path + ("hosts", index)
            if c.is_type(where, host, str) and (len(host) > 253 or not WEBSITE.fullmatch(host)):
                c.add(where, f"\"{shown(host)}\" is not the name of a website (for example login.example.org, "
                             "without https:// and without a path).",
                      f"\"{shown(host)}\" ist kein Name einer Website (zum Beispiel login.example.org, ohne "
                      "https:// und ohne Pfad).")
    _one_of_two(c, path, app, "open", "window", "browser")


def _kiosk(c, path, kiosk):
    c.keys(path, kiosk, ("enabled", "packages", "web_apps"), ("enabled",))
    enabled = "enabled" in kiosk and c.is_type(path + ("enabled",), kiosk["enabled"], bool) and kiosk["enabled"]
    lists = {}
    for key in ("packages", "web_apps"):
        lists[key] = kiosk.get(key, [])
        if not c.is_type(path + (key,), lists[key], list):
            lists[key] = None
    seen = set()
    for index, name in enumerate(lists["packages"] or []):
        if c.is_type(path + ("packages", index), name, str):
            _package(c, path + ("packages", index), name, seen)
    seen = set()
    for index, url in enumerate(lists["web_apps"] or []):
        where = path + ("web_apps", index)
        if c.is_type(where, url, str):
            _website(c, where, url, seen)
    if enabled and lists["packages"] == [] and not lists["web_apps"]:
        c.add(path + ("packages",), "the kiosk is enabled, but \"packages\" names no app.",
              "der Kiosk ist eingeschaltet, aber \"packages\" nennt keine App.")


def _account(c, path, account, seen):
    if "@" in account:
        c.add(path, "Android needs the numeric Google account ID here, not the e-mail address. The account's owner "
                    "finds it with \"people.get\" for people/me in Google's People API: the digits after \"people/\".",
              "Android braucht hier die Nummer des Google-Kontos (Google-Konto-ID), nicht die E-Mail-Adresse. Wer "
              "das Konto besitzt, findet sie mit \"people.get\" für people/me in Googles People API: die Ziffern "
              "hinter \"people/\".")
    elif not ACCOUNT.fullmatch(account):
        c.add(path, "a Google account ID has only digits (usually 21), without \"people/\".",
              "eine Google-Konto-ID besteht nur aus Ziffern (meist 21), ohne \"people/\".")
    elif not account.strip("0"):
        c.add(path, "the Google account ID is still an example value.",
              "die Google-Konto-ID ist noch ein Beispielwert.")
    elif account in seen:
        c.add(path, "this Google account ID is listed twice.", "diese Google-Konto-ID steht doppelt in der Liste.")
    seen.add(account)


def _at_most(c, path, items, most):
    if len(items) > most:
        c.add(path, f"\"{path[-1]}\" can have at most {most} entries.",
              f"\"{path[-1]}\" kann höchstens {most} Einträge haben.")


def _item(c, path, item, seen):
    """An app, or the address of a bookmark, that was not listed before."""
    if c.is_type(path, item, str):
        (_website if "://" in item else _package)(c, path, item, seen)


def _named_items(c, path, obj, key, names, english, german, seen):
    """The name of a folder or of a set, which occurs once whatever its
    capitals, and its items."""
    text = c.text(path, obj, key)
    if text is not None:
        name = text.strip()
        if _length(name) > ITEM_NAME_MAX or re.search(r"[\x00-\x1f\x7f-\x9f]", name):
            c.add(path + (key,), f"\"{key}\" is a name of at most {ITEM_NAME_MAX} characters in one line.",
                  f"\"{key}\" ist ein Name mit höchstens {ITEM_NAME_MAX} Zeichen in einer Zeile.")
        elif name.lower() in names:
            c.add(path + (key,), f"{english} \"{shown(name)}\" is listed twice.",
                  f"{german} \"{shown(name)}\" steht doppelt in der Liste.")
        else:
            names.add(name.lower())
    if "items" in obj and c.is_type(path + ("items",), obj["items"], list):
        if not obj["items"]:
            c.add(path + ("items",), "\"items\" is empty.", "\"items\" ist leer.")
        _at_most(c, path + ("items",), obj["items"], ITEMS_MAX)
        for index, item in enumerate(obj["items"]):
            _item(c, path + ("items", index), item, seen)


def _pages(c, path, pages, seen):
    """The pages beside the dock: each a list of apps, bookmarks and folders."""
    names, entries = set(), 0
    for number, page in enumerate(pages):
        if not c.is_type(path + (number,), page, list):
            continue
        entries += len(page)
        if not page:
            c.add(path + (number,), "a page is empty.", "eine Seite ist leer.")
        for index, entry in enumerate(page):
            where = path + (number, index)
            if isinstance(entry, dict):
                c.keys(where, entry, ("folder", "items"), ("folder", "items"))
                _named_items(c, where, entry, "folder", names, "the folder", "der Ordner", seen)
            else:
                _item(c, where, entry, seen)
    _at_most(c, path, pages, PAGES_MAX)
    if entries > ENTRIES_MAX:
        c.add(path, f"\"pages\" can have at most {ENTRIES_MAX} entries together.",
              f"\"pages\" kann zusammen höchstens {ENTRIES_MAX} Einträge haben.")


def _home(c, path, home):
    """What stands where on the start screen."""
    c.keys(path, home, ("dock", "pages"))
    lists = {}
    for key in ("dock", "pages"):
        entries = home.get(key, [])
        lists[key] = entries if c.is_type(path + (key,), entries, list) else []
    seen = set()
    for index, entry in enumerate(lists["dock"]):
        _item(c, path + ("dock", index), entry, seen)
    _at_most(c, path + ("dock",), lists["dock"], DOCK_MAX)
    _pages(c, path + ("pages",), lists["pages"], seen)


def _app_sets(c, path, sets):
    """Apps that belong together, for a teacher to choose from."""
    _at_most(c, path, sets, SETS_MAX)
    names = set()
    for index, entry in enumerate(sets):
        where = path + (index,)
        if c.is_type(where, entry, dict):
            c.keys(where, entry, ("name", "items"), ("name", "items"))
            _named_items(c, where, entry, "name", names, "the app set", "die App-Auswahl", set())


def _names(c, path, names, apps, english, german):
    """Names out of APPS: what the school does not want of the standard list, or wants on top of it."""
    seen, known = set(), ", ".join(apps)
    for index, name in enumerate(names):
        if not c.is_type(path + (index,), name, str):
            continue
        if name not in apps:
            c.add(path + (index,), f"\"{shown(name)}\" {english} (there are: {known}).",
                  f"\"{shown(name)}\" {german} (es gibt: {known}).")
        elif name in seen:
            c.add(path + (index,), f"\"{name}\" is listed twice.", f"\"{name}\" steht doppelt in der Liste.")
        seen.add(name)


def check(doc):
    """The problems of a parsed android.json (goldfish_config.Document)."""
    c = config.Checker(doc)
    if not c.is_type((), doc.data, dict):
        return c.problems
    c.version(doc.data)
    c.keys((), doc.data, ("version", "apps", "add", "remove", "extra", "kiosk", "factory_reset_accounts",
                           "web_apps", "home", "app_sets", "themed_icons"))
    for key in ("apps", "add"):
        seen = set()
        if key in doc.data and c.is_type((key,), doc.data[key], list):
            for index, app in enumerate(doc.data[key]):
                _app(c, (key, index), app, seen)
    if "remove" in doc.data and c.is_type(("remove",), doc.data["remove"], list):
        _names(c, ("remove",), doc.data["remove"], STANDARD_APPS, "is not in the standard list", "steht nicht in der Standardliste")
    if "extra" in doc.data and c.is_type(("extra",), doc.data["extra"], list):
        _names(c, ("extra",), doc.data["extra"], EXTRA_APPS, "is not an app that Guppy brings only on request",
               "ist keine App, die Guppy nur auf Wunsch mitbringt")
    for key in ("add", "remove", "extra"):
        if key in doc.data and "apps" in doc.data:
            c.add((key,), f"\"{key}\" changes the standard list, \"apps\" replaces it: use one or the other.",
                  f"\"{key}\" ändert die Standardliste, \"apps\" ersetzt sie: Nur eines von beiden geht.")
    websites, seen = doc.data.get("web_apps", []), set()
    if c.is_type(("web_apps",), websites, list):
        for index, app in enumerate(websites):
            _web_app(c, ("web_apps", index), app, seen)
    if "kiosk" in doc.data and c.is_type(("kiosk",), doc.data["kiosk"], dict):
        _kiosk(c, ("kiosk",), doc.data["kiosk"])
    accounts = doc.data.get("factory_reset_accounts", [])
    if c.is_type(("factory_reset_accounts",), accounts, list):
        found = set()
        for index, account in enumerate(accounts):
            if c.is_type(("factory_reset_accounts", index), account, str):
                _account(c, ("factory_reset_accounts", index), account, found)
    if "home" in doc.data and c.is_type(("home",), doc.data["home"], dict):
        _home(c, ("home",), doc.data["home"])
    if "app_sets" in doc.data and c.is_type(("app_sets",), doc.data["app_sets"], list):
        _app_sets(c, ("app_sets",), doc.data["app_sets"])
    if "themed_icons" in doc.data:
        c.is_type(("themed_icons",), doc.data["themed_icons"], bool)
    return c.problems


def _too_deep(text):
    """More than 64 levels, as Guppy counts them, before anything recursive
    looks at the text."""
    depth = 0
    for mark in re.finditer(r'"(?:[^"\\]|\\.)*"|[\[{\]}]', text, re.S):
        depth += {"[": 1, "{": 1, "]": -1, "}": -1}.get(mark.group(0), 0)
        if depth > 64:
            return True
    return False


def read(raw):
    """android.json from its bytes, checked. Raises goldfish_config.ConfigError."""
    if len(raw) > JSON_LIMIT:
        raise config.problem(FILE, "the file is larger than 256 KiB.", "die Datei ist größer als 256 KiB.")
    if _too_deep(config.decode(FILE, raw)):
        raise config.problem(FILE, "the file is nested too deeply.", "die Datei ist zu tief verschachtelt.")
    doc = config.parse(FILE, raw)
    problems = check(doc)
    if problems:
        raise config.ConfigError(problems)
    return doc.data


# --- android.json of the school -------------------------------------------------------------

def load():
    """The school's android.json, or None."""
    try:
        with open(STORE, "rb") as f:
            return read(f.read())
    except (OSError, config.ConfigError):
        return None


def put(data):
    """Keep DATA (checked with read); None takes it away."""
    if data is None:
        try:
            os.remove(STORE)
        except FileNotFoundError:
            pass
    else:
        config.write_file(STORE, data, 0o600)


def listed():
    """The app entries: the whole list, or what the school puts on top of the standard list."""
    data = load() or {}
    return data.get("apps", []) + data.get("add", [])


def standard():
    """The apps with a name that the tablets of this school get, {name: package}: the standard list without "remove" and with
    "extra". An entry of the school's own for one of these apps replaces it."""
    data = load() or {}
    if "apps" in data:
        return {}
    own = {a["package"] for a in data.get("add", [])}
    names = {**{name: package for name, package in STANDARD_APPS.items() if name not in data.get("remove", [])},
             **{name: EXTRA_APPS[name] for name in data.get("extra", [])}}
    return {name: package for name, package in names.items() if package not in own}


def chosen():
    """The packages the tablets of this school get."""
    return {a["package"] for a in listed()} | set(standard().values())


def sources():
    """What a cache may load for this school."""
    entries, names = listed(), standard()
    return {"fdroid": sorted({a["package"] for a in entries if a["source"] == "fdroid"}
                             | {package for name, package in names.items() if name not in {**STANDARD_ADDRESSES, **STANDARD_RELEASES}}),
            "addresses": sorted({a["source"] for a in entries if a["source"] not in ("fdroid", "server")}
                                | {address for name in names for address in STANDARD_ADDRESSES.get(name, [])}),
            "releases": [{"repository": repository, "file": file}
                         for name in names for repository, file in STANDARD_RELEASES.get(name, [])]}


def clean_sources(data):
    """Sources another server sent: only what has the right form."""
    data = data if isinstance(data, dict) else {}

    releases = data.get("releases") if isinstance(data.get("releases"), list) else []       # an older server sends none

    def texts(key, good):
        values = data.get(key) if isinstance(data.get(key), list) else []
        return sorted({v for v in values if isinstance(v, str) and good(v)})[:2000]
    return {"fdroid": texts("fdroid", lambda v: len(v) <= PACKAGE_MAX and PACKAGE.fullmatch(v)),
            "addresses": texts("addresses", is_address),
            "releases": [{"repository": it["repository"], "file": it["file"]} for it in releases[:100]
                         if isinstance(it, dict) and REPOSITORY.fullmatch(str(it.get("repository"))) and RELEASE_FILE.fullmatch(str(it.get("file")))]}


# --- Reading an APK --------------------------------------------------------------------------

class ApkError(Exception):
    """Why an APK is not taken, in English and German. "entry" holds the
    package, version and signer if they could be read."""

    def __init__(self, english, german, entry=None):
        super().__init__(english)
        self.english, self.german, self.entry = english, german, entry

    def text(self, german=False):
        return self.german if german else self.english


def damaged():
    return ApkError("The file is no complete, signed APK.", "Die Datei ist keine vollständige, signierte APK.")


class _Reader:
    """Length-prefixed parts of the APK Signing Block (little endian)."""

    def __init__(self, data):
        self.data, self.pos = data, 0

    def take(self, count):
        part = self.data[self.pos:self.pos + count]
        if count < 0 or len(part) != count:
            raise ValueError("cut off")
        self.pos += count
        return part

    def number(self):
        return struct.unpack("<I", self.take(4))[0]

    def part(self):
        return _Reader(self.take(self.number()))

    def parts(self):
        while self.pos < len(self.data):
            yield self.part()


# The schemes v2, v3 and v3.1 (source.android.com, "APK signature scheme").
_SCHEMES = {0x7109871a: "v2", 0xf05368c0: "v3", 0x1b93ad61: "v3.1"}
_DIGESTS = {0x0101: "sha256", 0x0102: "sha512", 0x0103: "sha256", 0x0104: "sha512", 0x0201: "sha256",
            0x0202: "sha512", 0x0301: "sha256"}


def _sections(f, size):
    """(start of the signing block, its pairs, start of the central
    directory, start of the end record) of an APK."""
    tail_start = max(0, size - 65557)
    f.seek(tail_start)
    tail = f.read()
    at = tail.rfind(b"PK\x05\x06")
    if at < 0 or len(tail) - at < 22:
        raise ValueError("no end record")
    end = tail_start + at
    directory = struct.unpack("<I", tail[at + 16:at + 20])[0]
    if directory + struct.unpack("<I", tail[at + 12:at + 16])[0] != end or directory < 32:
        raise ValueError("no directory before the end record")
    f.seek(directory - 24)
    footer = f.read(24)
    if footer[8:] != b"APK Sig Block 42":
        raise ApkError("The APK has only the old signature (v1). Tablets with Android 11 need the newer one (v2).",
                       "Die APK hat nur die alte Signatur (v1). Tablets mit Android 11 brauchen die neuere (v2).")
    length = struct.unpack("<Q", footer[:8])[0]
    start = directory - length - 8
    if start < 0 or length < 24 or length > 64 * 2 ** 20:
        raise ValueError("wrong block size")
    f.seek(start)
    if struct.unpack("<Q", f.read(8))[0] != length:
        raise ValueError("wrong block size")
    block, pairs = _Reader(f.read(length - 24)), {}
    while block.pos < len(block.data):
        count = struct.unpack("<Q", block.take(8))[0]
        pair = block.take(count)
        pairs[struct.unpack("<I", pair[:4])[0]] = pair[4:]
    return start, pairs, directory, end


def _content_digest(f, size, sections, name):
    """The digest of everything but the signing block, in chunks of 1 MiB."""
    start, _pairs, directory, end = sections
    digests = []

    def add(data):
        digests.append(hashlib.new(name, b"\xa5" + struct.pack("<I", len(data)) + data).digest())
    for first, last in ((0, start), (directory, end)):
        f.seek(first)
        while first < last:
            data = f.read(min(2 ** 20, last - first))
            if not data:
                raise ValueError("cut off")
            add(data)
            first += len(data)
    f.seek(end)
    record = bytearray(f.read(size - end))
    record[16:20] = struct.pack("<I", start)     # as if there were no signing block
    add(bytes(record))
    return hashlib.new(name, b"\x5a" + struct.pack("<I", len(digests)) + b"".join(digests)).digest()


def _signers(f, size):
    """The SHA-256 of the signing certificates, after checking that the
    contents are the signed ones. That the signature itself is genuine is
    checked by Android on every tablet."""
    sections = _sections(f, size)
    found, digests = set(), {}
    for key, scheme in _SCHEMES.items():
        if key not in sections[1]:
            continue
        for signer in _Reader(sections[1][key]).part().parts():
            signed = signer.part()
            for digest in signed.part().parts():
                name = _DIGESTS.get(digest.number())
                if name:
                    digests.setdefault(name, set()).add(digest.part().data)
            certificates = [c.data for c in signed.part().parts()]
            if not certificates:
                raise ValueError(f"{scheme}: no certificate")
            found.add(hashlib.sha256(certificates[0]).hexdigest())
    if not found:
        raise ApkError("The APK has only the old signature (v1). Tablets with Android 11 need the newer one (v2).",
                       "Die APK hat nur die alte Signatur (v1). Tablets mit Android 11 brauchen die neuere (v2).")
    if not digests or any(values != {_content_digest(f, size, sections, name)} for name, values in digests.items()):
        raise ValueError("the contents are not the signed ones")
    return found


def _strings(chunk):
    """The string pool of a binary XML file."""
    count, _styles, flags, start = struct.unpack("<IIII", chunk[8:24])
    utf8, strings = bool(flags & 0x100), []
    if count > len(chunk) // 4:
        raise ValueError("string pool")
    for index in range(count):
        at = start + struct.unpack("<I", chunk[28 + 4 * index:32 + 4 * index])[0]

        def length(at):
            if utf8:
                first = chunk[at]
                return (((first & 0x7f) << 8) | chunk[at + 1], at + 2) if first & 0x80 else (first, at + 1)
            first = struct.unpack("<H", chunk[at:at + 2])[0]
            if first & 0x8000:
                return ((first & 0x7fff) << 16) | struct.unpack("<H", chunk[at + 2:at + 4])[0], at + 4
            return first, at + 2
        size, at = length(at)
        if utf8:
            size, at = length(at)
            strings.append(chunk[at:at + size].decode("utf-8", "replace"))
        else:
            strings.append(chunk[at:at + 2 * size].decode("utf-16-le", "replace"))
    return strings


_NAMES = {0x0101021b: "versionCode", 0x0101021c: "versionName", 0x01010576: "versionCodeMajor"}


def _manifest(data):
    """The attributes of <manifest> in a binary AndroidManifest.xml."""
    if struct.unpack("<H", data[:2])[0] != 0x0003:
        raise ValueError("no binary XML")
    pos, strings, resources = struct.unpack("<H", data[2:4])[0], [], []
    while pos + 8 <= len(data):
        kind, header, size = struct.unpack("<HHI", data[pos:pos + 8])
        if size < 8 or pos + size > len(data):
            raise ValueError("chunk")
        chunk = data[pos:pos + size]
        if kind == 0x0001:
            strings = _strings(chunk)
        elif kind == 0x0180:
            resources = struct.unpack(f"<{(size - header) // 4}I", chunk[header:header + (size - header) // 4 * 4])
        elif kind == 0x0102:                                     # the first element
            _ns, name, first, step, count = struct.unpack("<IIHHH", chunk[header:header + 14])
            if strings[name] != "manifest":
                raise ValueError("no manifest")
            values = {}
            for index in range(count):
                at = header + first + index * step
                _ns, key, raw, _size, _zero, kind, value = struct.unpack("<IIIHBBI", chunk[at:at + 20])
                key = _NAMES.get(resources[key] if key < len(resources) else 0, strings[key])
                if raw != 0xffffffff:
                    values[key] = strings[raw]
                elif kind == 0x03:
                    values[key] = strings[value]
                else:
                    values[key] = value
            return values
        pos += size
    raise ValueError("no manifest")


def _too_large():
    return ApkError("The APK is larger than 1 GiB.", "Die APK ist größer als 1 GiB.")


def _read_part(path):
    """The facts of one signed APK, "split" is its name if it is only a part."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        signers = _signers(f, size)
    with zipfile.ZipFile(path) as apk:
        info = apk.getinfo("AndroidManifest.xml")
        if info.file_size > 8 * 2 ** 20:
            raise ValueError("manifest too large")
        manifest = _manifest(apk.read(info))
    package = manifest.get("package")
    code = (int(manifest.get("versionCodeMajor", 0)) << 32) | int(manifest.get("versionCode", 0))
    if not isinstance(package, str) or len(package) > PACKAGE_MAX or not PACKAGE.fullmatch(package):
        raise ValueError("package name")
    name = "".join(ch for ch in str(manifest.get("versionName", "")) if ch.isprintable())[:100]
    return {"package": package, "version_code": code, "version_name": name, "signers": sorted(signers)}, manifest.get("split")


def _read_parts(path, names):
    """The facts of an app in several parts, one ZIP file: .apks, .xapk or
    .apkm. Every part is unpacked and checked, one after the other. No name
    in the file is used as a path, and what comes out is counted: the sizes
    in the file can be wrong on purpose. Each tablet chooses its parts."""
    apks = [name for name in names if name.lower().endswith(".apk")]
    if len(names) > ENTRIES_IN_FILE or len(apks) > PARTS_MAX or len(set(names)) != len(names):
        raise ValueError("too many files")
    app, left = None, UNPACKED_MAX
    identity = set()
    with zipfile.ZipFile(path) as archive:
        for name in apks:
            with tempfile.NamedTemporaryFile(dir=os.path.dirname(os.path.abspath(path)), prefix=".part-") as part:
                with archive.open(name) as source:
                    while data := source.read(2 ** 20):
                        left -= len(data)
                        if left < 0:
                            raise _too_large()
                        part.write(data)
                part.flush()
                facts, split = _read_part(part.name)
            identity.add((facts["package"], facts["version_code"], tuple(facts["signers"])))
            if len(identity) > 1:
                raise ApkError("The parts in this file do not belong together: they are of different apps, versions or makers.",
                               "Die Teile in dieser Datei gehören nicht zusammen: Sie sind von verschiedenen Apps, Versionen "
                               "oder Herausgebern.")
            if not split:
                app = app or facts
    if app is None:
        raise _only_a_part()
    return app


def _extra_files():
    """Files for Android/obb. Guppy may not put them there and refuses the app."""
    return ApkError("This app brings large extra files (OBB) that the tablets cannot take over. Without them it would not work. "
                    "Ask the publisher for a version without extra files.",
                    "Diese App bringt große Zusatzdateien (OBB) mit, die die Tablets nicht übernehmen können. Ohne sie würde "
                    "die App nicht laufen. Bitte beim Herausgeber nach einer Fassung ohne Zusatzdateien fragen.")


def _closed():
    """No ZIP file at all: an .apkm of the older kind, or something else. How the file was called is not known here."""
    return ApkError("This file is no app that can be opened. If its name ends with .apkm, it is encrypted: only the app of the "
                    "website it comes from can open it. Ask the publisher for an APK, APKS or XAPK.",
                    "Diese Datei ist keine App, die sich öffnen lässt. Endet ihr Name auf .apkm, ist sie verschlüsselt: Nur die "
                    "App der Website, von der sie stammt, kann sie öffnen. Bitte beim Herausgeber nach einer APK, APKS oder "
                    "XAPK fragen.")


def _only_a_part():
    return ApkError("This file is only one part of an app. The school server needs the complete app: one APK, or all parts "
                    "in one file (.apks, .xapk, .apkm).",
                    "Diese Datei ist nur ein Teil einer App. Der Schulserver braucht die ganze App: eine APK oder alle Teile "
                    "in einer Datei (.apks, .xapk, .apkm).")


def read_apk(path):
    """{"package", "version_code", "version_name", "signers", "size",
    "sha256"} of an APK or an app in several parts. Raises ApkError."""
    try:
        size = os.path.getsize(path)
        if size > APK_MAX:
            raise _too_large()
        with open(path, "rb") as f:
            if f.read(2) != b"PK":
                raise _closed()
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
        if "AndroidManifest.xml" not in names and any(name.lower().endswith(".apk") for name in names):
            if any(name.lower().endswith(".obb") for name in names):
                raise _extra_files()
            facts = _read_parts(path, names)
        else:
            facts, split = _read_part(path)
            if split:
                raise _only_a_part()
        return {**facts, "size": size, "sha256": gs.file_sha256(path)}
    except ApkError:
        raise
    except (OSError, ValueError, KeyError, IndexError, TypeError, struct.error, zipfile.BadZipFile, EOFError,
            NotImplementedError, RuntimeError, MemoryError) as error:
        raise damaged() from error
    except Exception as error:  # zlib.error and whatever else a damaged ZIP file causes
        raise damaged() from error


# --- The uploaded APKs ---------------------------------------------------------------------------

def uploaded():
    """{package: facts} of the kept APKs whose file is there."""
    data = gs.read_world_json(APPS + "/index.json")
    return {package: facts for package, facts in data.items()
            if PACKAGE.fullmatch(package) and isinstance(facts, dict) and os.path.isfile(apk_path(package))}


def apk_path(package):
    return os.path.join(APPS, package + ".apk")


def wanted_signer(package):
    """The signer android.json names for PACKAGE from this server, or None."""
    for app in listed():
        if app["package"] == package and app["source"] == "server":
            return app["signer"].replace(":", "").lower()
    return None


def take_apk(path):
    """Checks the APK at PATH (in the directory APPS) and keeps it under its
    name, in place of the version before. Raises ApkError; then PATH stays."""
    facts = read_apk(path)
    package = facts["package"]
    wanted = wanted_signer(package)
    if package == OWN_PACKAGE:
        raise ApkError("Guppy updates itself.", "Guppy aktualisiert sich selbst.")
    if wanted is None:
        raise ApkError(f"{package} is not in the list with the source \"server\".",
                       f"{package} steht nicht mit der Quelle \"server\" in der Liste.", facts)
    if wanted not in facts["signers"]:
        raise ApkError(f"{package} is signed by somebody else than the list names.",
                       f"{package} ist von jemand anderem signiert als in der Liste angegeben.")
    index = uploaded()
    if facts["version_code"] < index.get(package, {}).get("version_code", 0):
        raise ApkError(f"A newer version of {package} is here already.",
                       f"Von {package} ist schon eine neuere Version da.")
    os.chmod(path, 0o600)
    os.replace(path, apk_path(package))
    config.write_file(APPS + "/index.json", {**index, package: facts}, 0o600)
    return facts


def add_entry(facts):
    """Puts an uploaded app into the list."""
    data = load() or {"version": 1}
    key = "apps" if "apps" in data else "add"
    before = [a for a in data.get(key, []) if a["package"] == facts["package"]]
    apps = [a for a in data.get(key, []) if a["package"] != facts["package"]]
    entry = {**(before[0] if before else {}), "package": facts["package"], "source": "server", "signer": facts["signers"][0]}
    put({**data, key: apps + [entry]})


def add_free(package, signer):
    """Puts an app of F-Droid into the list. An app of the standard list only
    comes back into it. Nothing changes if it is there already."""
    if not PACKAGE.fullmatch(package) or len(package) > PACKAGE_MAX or not FINGERPRINT.fullmatch(signer):
        raise ValueError("app")
    if package in chosen():
        return
    data = load() or {"version": 1}
    usual = next((name for name, standard in STANDARD_APPS.items() if standard == package), None)
    if "apps" not in data and usual in data.get("remove", []):
        rest = [name for name in data["remove"] if name != usual]
        data = {**data, "remove": rest}
        if not rest:
            del data["remove"]
        put(data)
        return
    key = "apps" if "apps" in data else "add"
    data = {**data, key: data.get(key, []) + [{"package": package, "source": "fdroid", "signer": signer}]}
    put(read(json.dumps(data).encode()))      # the limits of the file, too


def set_extra(name, on):
    """Puts one of the extra apps on top of the standard list, or takes it away again."""
    data = load() or {"version": 1}
    if name not in EXTRA_APPS or "apps" in data:
        raise ValueError("extra")
    extra = [other for other in data.get("extra", []) if other != name] + ([name] if on else [])
    data = {**data, "extra": extra}
    if not extra:
        del data["extra"]
    put(data)


def drop_free(package):
    """Takes an app of F-Droid out of "apps" or "add"."""
    data = load()
    if data is None:
        return
    key = "apps" if "apps" in data else "add"
    apps = [app for app in data.get(key, []) if app["package"] != package or app["source"] != "fdroid"]
    data = {**data, key: apps}
    if key == "add" and not apps:
        del data["add"]
    put(data)


def drop_apk(package):
    index = uploaded()
    if index.pop(package, None) is not None:
        os.remove(apk_path(package))
        config.write_file(APPS + "/index.json", index, 0o600)


def apps_answer():
    """The answer of /v1/android/apps: only what the list names."""
    wanted = {a["package"] for a in listed() if a["source"] == "server"}
    return {"apps": [{"package": package, **{key: facts[key] for key in
                                             ("version_code", "version_name", "size", "sha256")}}
                     for package, facts in sorted(uploaded().items()) if package in wanted]}


# --- Range requests -----------------------------------------------------------------------------

def byte_range(header, size):
    """(first, last) of a Range header with one part, None if there is
    nothing to follow (the whole file then). Raises ValueError for 416."""
    match = re.fullmatch(r"bytes=(\d{0,18})-(\d{0,18})", (header or "").strip())
    if not match or match.groups() == ("", ""):
        return None
    first, last = match.groups()
    if not first:
        first, last = max(0, size - int(last)), size - 1
    else:
        first, last = int(first), min(int(last), size - 1) if last else size - 1
    if first >= size or first > last:
        raise ValueError("range")
    return first, last


# --- The page "Tablets" of the app Schulserver ----------------------------------------------------

class Admin:
    """The requests of the page, answered in the app's root helper
    (goldfish-server-admin):

        {"command": "tablets_status"}
            -> {"file": {"apps": [PACKAGE], "kiosk": [PACKAGE or address],
                "unsigned": [PACKAGE] (F-Droid, without "signer"),
                "free": [PACKAGE] (F-Droid, not of the standard list)} or null,
                "chosen": [PACKAGE] (what the tablets get),
                "extra": {NAME: wanted} (the extra apps the school can switch),
                "apps": [facts with "listed"], "missing": [PACKAGE],
                "distribute"}
        {"command": "tablets_put", "text" | null}
        {"command": "tablets_get"}              -> {"text"}
        {"command": "tablets_upload", "data": base64, "first", "last"}
            -> after the last piece {"app": facts}, with "unlisted": true if
               the list does not name it yet; the file then waits for
        {"command": "tablets_add"}              -> {"app": facts}
        {"command": "tablets_drop", "package"}
        {"command": "tablets_add_free", "package", "signer"}
        {"command": "tablets_drop_free", "package"}
        {"command": "tablets_extra", "name", "on"}

    A failure is {"error": German text}."""

    def __init__(self):
        self.waiting, self.size = None, 0

    @property
    def path(self):
        return os.path.join(APPS, ".upload")

    def answer(self, request):
        work = getattr(self, "do_" + str(request.get("command", ""))[len("tablets_"):], None)
        if work is None:
            return {"error": "unknown command"}
        try:
            return work(request)
        except config.ConfigError as error:
            return {"error": error.text(True)}
        except ApkError as error:
            return {"error": error.text(True)}
        except ValueError:
            return {"error": "Die Eingabe ist nicht gültig."}
        except OSError as error:
            return {"error": f"Nicht gespeichert ({os.strerror(error.errno) if error.errno else 'Fehler'})."}

    def do_status(self, _request):
        data, file = load(), None
        if data is not None:
            kiosk = data.get("kiosk") or {}
            apps = data.get("apps", []) + data.get("add", [])
            file = {"apps": [a["package"] for a in apps], "unsigned": [a["package"] for a in apps if "signer" not in a],
                    "free": [a["package"] for a in apps if a["source"] == "fdroid"],
                    "kiosk": kiosk.get("packages", []) + kiosk.get("web_apps", []) if kiosk.get("enabled") else []}
        names, kept = {a["package"] for a in listed() if a["source"] == "server"}, uploaded()
        own = {a["package"] for a in listed()}
        extra = {} if "apps" in (data or {}) else {name: name in (data or {}).get("extra", [])
                                                   for name, package in EXTRA_APPS.items() if package not in own}
        return {"file": file, "chosen": sorted(chosen()), "extra": extra, "distribute": gs.distributing(), "missing": sorted(names - set(kept)),
                "apps": [{**facts, "listed": package in names} for package, facts in sorted(kept.items())]}

    def do_put(self, request):
        text = request.get("text")
        put(None if text is None else read(str(text).encode()))
        return {"ok": True}

    def do_get(self, _request):
        data = load()
        return {"error": "Keine Datei vorhanden."} if data is None else {"text": config.dumps(data)}

    def do_upload(self, request):
        import base64
        data = base64.b64decode(str(request.get("data", "")), validate=True)
        first = request.get("first") is True
        if first:
            os.makedirs(APPS, mode=0o700, exist_ok=True)
            self.waiting, self.size = None, 0
            self.drop_upload()
        self.size += len(data)
        if self.size > APK_MAX:
            self.drop_upload()
            raise ApkError("The APK is larger than 1 GiB.", "Die APK ist größer als 1 GiB.")
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | (os.O_CREAT | os.O_EXCL if first else 0), 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if request.get("last") is not True:
            return {"ok": True}
        try:
            return {"app": take_apk(self.path)}
        except ApkError as error:
            if error.entry:
                self.waiting = error.entry
                return {"app": error.entry, "unlisted": True}
            self.drop_upload()
            raise

    def do_add(self, _request):
        if self.waiting is None:
            raise ValueError("nothing waits")
        add_entry(self.waiting)
        self.waiting = None
        return {"app": take_apk(self.path)}

    def do_drop(self, request):
        drop_apk(str(request.get("package")))
        return {"ok": True}

    def do_add_free(self, request):
        add_free(str(request.get("package")), str(request.get("signer")))
        return {"ok": True}

    def do_drop_free(self, request):
        drop_free(str(request.get("package")))
        return {"ok": True}

    def do_extra(self, request):
        set_extra(str(request.get("name")), request.get("on") is True)
        return {"ok": True}

    def drop_upload(self):
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
