"""The device configuration package of Goldfish OS (version 2).

A package is a directory of JSON files, one per topic. Every file is
optional; a missing file means the default (or the feature is off). Files
with other names are ignored, so that a newer package (or a later control
server) can carry topics an older image does not know yet.

    device.json     room and number of this device (name <room>-<number>),
                    its update channel ("updates")
    network.json    the Wi-Fi network (name, password, hidden); the copy kept
                    on the device has no password (it is in NetworkManager's
                    connection, readable by root only)
    admin.json      the admin password (never stored as a file on the
                    device); from a school server the two hashes it holds
                    instead (password_hash, boot_hash), never the password
    apps.json       the Flatpak apps (instead of, or changing, the image's list)
    desktop.json    Firefox bookmarks, wallpaper, pointer speeds, layout of the
                    desktop (taskbar or dock), appearance of the shared account
                    (style, accent colour, a wallpaper of the selection)
    rooms.json      the school's rooms and the printers of each room
                    (absent: free input of the room, automatic printer
                    discovery in the network)
    netdrives.json  network drives for the sign-in window "My files"
    classroom.json  the school's key of the classroom management (an
                    OpenSSH Ed25519 private key without passphrase); on a
                    pupil device kept encrypted with the admin password
                    (goldfish_school_key), readable by root only
    server.json     the school server (or a cache) this device pairs with:
                    its kind, address and the SHA-256 fingerprint of its
                    certificate (see
                    server/); kept on the device, never distributed

Where packages come from: the GOLDFISH drive of the installer stick (the
installer checks every file before it erases the disk), the first-boot
directory the installer leaves (/var/lib/goldfish/setup/), and "Read from
stick" in Device setup. The applied files, without admin.json and without
the Wi-Fi password, are kept in /etc/goldfish/config/ in the same format
(classroom.json and server.json with mode 0600).

The files are often edited on Windows: UTF-8 with or without a byte order
mark, UTF-16 with a byte order mark ("Unicode" in Notepad) and CRLF line
ends are accepted; UTF-16 without a byte order mark is refused. Every
problem names the file, the line and the reason, in English and German.

Every file is an object with "version": 1. netdrives.json was a bare list
of services before it had a version; that form is still read (see
netdrive_services).
The schemas are described in README.md ("The configuration package").
"""

import ast
import base64
import hashlib
import json
import json.decoder
import os
import re
import urllib.parse

CONFIG_DIR = "/etc/goldfish/config"
SETUP_DIR = "/var/lib/goldfish/setup"
IMAGE_APP_LIST = "/usr/share/goldfish/flatpaks.list"
VERSION = 1
WALLPAPER_MAX_BYTES = 20 * 1024 * 1024

TOPICS = ("device", "network", "admin", "apps", "desktop", "rooms", "netdrives", "classroom", "server")
# Topics written to CONFIG_DIR (admin never is; network without the Wi-Fi
# password, see stored_network; classroom readable by root only).
STORED_TOPICS = ("device", "network", "apps", "desktop", "rooms", "netdrives", "classroom", "server")
# Stored topics that are secrets: root only, and encrypted with the device's
# TPM 2.0 where it has one (goldfish_secrets).
SECRET_TOPICS = ("classroom", "server")
# The roles of device.json: "teacher" marks the teacher PC of a room
# (classroom management without a password, not shown to others).
ROLES = ("teacher", "pupil")
# What device.json's "login" does at the start: "automatic" signs the shared
# account in (GDM's automatic login), "screen" shows the login screen, where
# a click on its name signs in without a password.
LOGINS = ("automatic", "screen")
# "daily_restart": desktop.json holds the school's value (the school server hands
# it out), device.json the device's own; "school" (default) follows the school.
SCHOOL_DAILY_RESTARTS = ("on", "off")
DAILY_RESTARTS = ("school", "on", "off")
# "keep_files": whether files saved only in the shared account are kept for a
# while after its reset (goldfish-home-cleanup). Like "daily_restart",
# desktop.json holds the school's value and device.json the device's own. The
# limits: name, default, smallest and largest value.
KEEP_LIMITS = (("session_mb", 500, 1, 100000), ("days", 14, 1, 365), ("disk_percent", 10, 1, 50))
# device.json "updates": the update channel, or a fixed version (its version
# tag); see goldfish_update.py.
UPDATE_CHANNELS = ("stable", "testing")
UPDATE_VERSION = re.compile(r"^[0-9]{4}\.[0-9]{2}\.[0-9]{2}\.[1-9][0-9]*$")
# The desktop layouts of desktop.json's "layout", the first is the default:
# "taskbar" (Dash to Panel and ArcMenu), "dock" (GNOME's top bar and Dash to
# Dock). Their dconf keys are the files of config/dconf/layouts/, installed
# in LAYOUTS_DIR (see layout_keyfile).
LAYOUTS = ("taskbar", "dock")
LAYOUTS_DIR = "/usr/share/goldfish/layouts"
# desktop.json "appearance": the shared account's default style, accent
# colour and wallpaper, the same values a person chooses in "Darstellung"
# (goldfish_appearance.py, which takes STYLES and ACCENTS from here).
# The wallpaper is a picture of the selection in the image (config/wallpapers/,
# installed in WALLPAPERS_DIR with wallpapers.json), named by its id (the
# file name without .jpg); desktop.json's own "wallpaper" wins over it.
STYLES = ("light", "dark")
ACCENTS = ("blue", "teal", "green", "yellow", "orange", "red", "pink", "purple", "slate")
WALLPAPER_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
WALLPAPERS_DIR = "/usr/share/backgrounds/goldfish"
# The layout goldfish-apply-setup --boot wrote into the dconf database
# goldfish-layout at this start (see booted_layout).
BOOTED_LAYOUT = "/run/goldfish/device-layout"
# desktop.json "account_name": the name of the shared account on the screen (the
# account itself is always "guest"). It is the comment field of /etc/passwd,
# where ":" ends the field, "," a part of it, and "&" stands for the user name.
ACCOUNT_NAME = re.compile(r"^[^\s:,&\x00-\x1f\x7f-\x9f](?:[^:,&\x00-\x1f\x7f-\x9f]{0,38}[^\s:,&\x00-\x1f\x7f-\x9f])?\Z")
LOCALE_CONF = "/etc/locale.conf"
# The placeholder of the example admin.json that must not reach a device.
EXAMPLE_ADMIN_PASSWORD = "change-me"
# The shortest password a device takes for its administration. Too many wrong
# entries lock nobody out (a pupil could lock out the school that way), so the
# length has to do it. It holds for both passwords of admin.json.
ADMIN_PASSWORD_MIN = 12
# What of the configuration the admin password may change (see
# goldfish_passwords); everything else takes the main password.
LESSON_TOPICS = ("desktop", "apps")
# Keys of desktop.json that belong to the main password all the same.
MAIN_DESKTOP_KEYS = ("account_name", "daily_restart", "keep_files")
# The placeholder of the example classroom.json: every school makes its own key.
EXAMPLE_SCHOOL_KEY = "generate-me"

NAME_PART = re.compile(r"^[a-z0-9]+$")
APP_ID = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}$")
QUEUE_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
# server.json: the school's pairing key (32 random bytes in base64, made by
# the configuration editor or "openssl rand -base64 32") and the device
# name of the school server (<room>-<number>).
PAIRING_KEY = re.compile(r"^[A-Za-z0-9+/]{43}=$")
SERVER_NAME = re.compile(r"^[a-z0-9]+-[a-z0-9]+$")
# admin.json as a school server hands it out: the account's crypt(3) hash
# (yescrypt, SHA-512, ...) and GRUB's PBKDF2 hash of the boot menu.
PASSWORD_HASH = re.compile(r"^\$(y|gy|7|2b|6|5)\$[./0-9A-Za-z$=]{8,400}$")
BOOT_HASH = re.compile(r"^grub\.pbkdf2\.sha512\.[0-9]{1,7}\.[0-9A-F]{16,256}\.[0-9A-F]{16,256}$")
DOMAIN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


# --- Problems --------------------------------------------------------------------

class Problem:
    """One problem in one file, with the line it was found on (0: the file
    as a whole) and the reason in English and German."""

    def __init__(self, file, line, english, german):
        self.file, self.line, self.english, self.german = file, line, english, german

    def text(self, german=False):
        reason = self.german if german else self.english
        if self.line:
            return f"{self.file}, {'Zeile' if german else 'line'} {self.line}: {reason}"
        return f"{self.file}: {reason}"

    def __str__(self):
        return self.text(False)


class ConfigError(Exception):
    """Raised with a list of problems."""

    def __init__(self, problems):
        super().__init__("; ".join(str(p) for p in problems))
        self.problems = problems

    def text(self, german=False):
        return "\n".join(p.text(german) for p in self.problems)


def problem(file, english, german, line=0):
    return ConfigError([Problem(file, line, english, german)])


# --- Reading JSON with line numbers ------------------------------------------------

_NUMBER = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][-+]?\d+)?")
_WS = re.compile(r"[ \t\n\r]*")


def _lines_of_values(text):
    """{path: line} for every value of a valid JSON text; a path is a tuple
    of keys and indexes, () is the whole document. Only called after
    json.loads succeeded, so the text is valid JSON."""
    lines = {}

    def skip(pos):
        return _WS.match(text, pos).end()

    def value(pos, path):
        pos = skip(pos)
        lines[path] = text.count("\n", 0, pos) + 1
        char = text[pos]
        if char == "{":
            pos = skip(pos + 1)
            if text[pos] == "}":
                return pos + 1
            while True:
                pos = skip(pos)
                key, pos = json.decoder.scanstring(text, pos + 1)
                pos = skip(pos)  # at ":"
                pos = skip(value(pos + 1, path + (key,)))
                if text[pos] == "}":
                    return pos + 1
                pos += 1  # ","
        if char == "[":
            pos = skip(pos + 1)
            if text[pos] == "]":
                return pos + 1
            index = 0
            while True:
                pos = skip(value(pos, path + (index,)))
                index += 1
                if text[pos] == "]":
                    return pos + 1
                pos += 1
        if char == '"':
            return json.decoder.scanstring(text, pos + 1)[1]
        # json.loads also takes NaN, Infinity and -Infinity.
        for word in ("true", "false", "null", "NaN", "Infinity", "-Infinity"):
            if text.startswith(word, pos):
                return pos + len(word)
        return _NUMBER.match(text, pos).end()

    value(0, ())
    return lines


class Document:
    """A parsed file: its data and the line of every value."""

    def __init__(self, file, data, lines):
        self.file, self.data, self.lines = file, data, lines

    def line(self, path):
        """The line of PATH, or of its nearest parent that exists."""
        path = tuple(path)
        while path and path not in self.lines:
            path = path[:-1]
        return self.lines.get(path, 0)


def decode(file, raw):
    """The text of a file's bytes: UTF-8 with or without byte order mark, or
    UTF-16 with a byte order mark (little or big endian, as Notepad's
    "Unicode"). Raises ConfigError for UTF-16 without a byte order mark,
    UTF-32 and other encodings."""
    if raw[:4] in (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff"):
        raise problem(file, "the file is not saved as UTF-8. Save it again with the encoding UTF-8.",
                      "die Datei ist nicht als UTF-8 gespeichert. Bitte mit der Codierung UTF-8 neu speichern.")
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        codec = "utf-16-le" if raw[:2] == b"\xff\xfe" else "utf-16-be"
        try:
            return raw[2:].decode(codec)
        except UnicodeDecodeError as error:
            line = raw[2:2 + error.start].decode(codec, errors="ignore").count("\n") + 1
            raise problem(file,
                          "the file is saved as UTF-16 but is damaged. Save it again with the encoding UTF-8.",
                          "die Datei ist als UTF-16 gespeichert, aber beschädigt. Bitte mit der Codierung "
                          "UTF-8 neu speichern.", line) from None
    if b"\x00" in raw:
        raise problem(file,
                      "the file is saved as UTF-16 without a byte order mark. Open it in an editor and save "
                      "it again with the encoding UTF-8.",
                      "die Datei ist als UTF-16 ohne Byte-Order-Mark gespeichert. Bitte im Editor öffnen und "
                      "mit der Codierung UTF-8 neu speichern.")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise problem(file, "the file is not saved as UTF-8. Save it again with the encoding UTF-8.",
                      "die Datei ist nicht als UTF-8 gespeichert. Bitte mit der Codierung UTF-8 neu speichern.",
                      raw[:error.start].count(b"\n") + 1)


# The messages of Python's JSON parser, in words for a teacher with Notepad.
JSON_ERRORS = (
    ("Illegal trailing comma", "a comma too many before } or ]",
     "ein Komma zu viel vor } oder ]"),
    ("Expecting property name", "expected a name in quotation marks (a comma too many?)",
     "hier fehlt ein Name in Anführungszeichen (ein Komma zu viel?)"),
    ("Expecting value", "expected a value (a comma too many, or a value missing?)",
     "hier fehlt ein Wert (ein Komma zu viel oder ein fehlender Wert?)"),
    ("Expecting ',' delimiter", "expected a comma (a comma or a quotation mark missing?)",
     "hier fehlt ein Komma (ein fehlendes Komma oder Anführungszeichen?)"),
    ("Expecting ':' delimiter", "expected a colon after the name",
     "hier fehlt ein Doppelpunkt nach dem Namen"),
    ("Unterminated string", "a text without closing quotation mark",
     "ein Text ohne schließendes Anführungszeichen"),
    ("Invalid control character", "a line break or tab inside a text",
     "ein Zeilenumbruch oder Tabulator innerhalb eines Textes"),
    ("Invalid \\escape", "a backslash \\ inside a text (write \\\\)",
     "ein Backslash \\ innerhalb eines Textes (\\\\ schreiben)"),
    ("Extra data", "more text after the end of the JSON (a { or [ too many?)",
     "weiterer Text nach dem Ende des JSON (ein { oder [ zu viel?)"),
)


def parse(file, raw):
    """A Document from the bytes of FILE; raises ConfigError for a syntax
    error, with its line."""
    text = decode(file, raw).replace("\r\n", "\n")
    if not text.strip():
        raise problem(file, "the file is empty.", "die Datei ist leer.")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        english, german = error.msg, error.msg
        for start, en, de in JSON_ERRORS:
            if error.msg.startswith(start):
                english, german = en, de
                break
        raise problem(file, f"the JSON is not valid in column {error.colno}: {english}.",
                      f"das JSON ist in Spalte {error.colno} ungültig: {german}.",
                      error.lineno)
    return Document(file, data, _lines_of_values(text))


# --- Checks per topic ---------------------------------------------------------------

TYPE_NAMES = {
    str: ("a text in quotation marks", "ein Text in Anführungszeichen"),
    bool: ("true or false", "true oder false"),
    list: ("a list [ ... ]", "eine Liste [ ... ]"),
    dict: ("an object { ... }", "ein Objekt { ... }"),
    float: ("a number", "eine Zahl"),
}


class Checker:
    """Collects the problems of one document."""

    def __init__(self, doc):
        self.doc = doc
        self.problems = []

    def add(self, path, english, german):
        self.problems.append(Problem(self.doc.file, self.doc.line(path), english, german))

    def is_type(self, path, value, kind):
        if kind is float:
            ok = isinstance(value, (int, float)) and not isinstance(value, bool)
        else:
            ok = isinstance(value, kind)
        if not ok:
            name = f"\"{path[-1]}\"" if path else "the file"
            name_de = f"\"{path[-1]}\"" if path else "die Datei"
            self.add(path, f"{name} must be {TYPE_NAMES[kind][0]}.", f"{name_de} muss {TYPE_NAMES[kind][1]} sein.")
        return ok

    def keys(self, path, obj, allowed, required=()):
        for key in obj:
            if allowed is not None and key not in allowed:
                self.add(path + (key,), f"unknown key \"{key}\" (allowed: {', '.join(allowed)}).",
                         f"unbekannter Schlüssel \"{key}\" (erlaubt: {', '.join(allowed)}).")
        for key in required:
            if key not in obj:
                self.add(path, f"\"{key}\" is missing.", f"\"{key}\" fehlt.")

    def text(self, path, obj, key, empty=False):
        """The text value of KEY in OBJ (None if missing or wrong)."""
        if key not in obj:
            return None
        value = obj[key]
        if not self.is_type(path + (key,), value, str):
            return None
        if not empty and not value.strip():
            self.add(path + (key,), f"\"{key}\" is empty.", f"\"{key}\" ist leer.")
            return None
        return value

    def version(self, obj):
        if "version" not in obj:
            self.add((), "\"version\": 1 is missing.", "\"version\": 1 fehlt.")
        elif obj["version"] != VERSION:
            self.add(("version",),
                     f"version {obj['version']!r} is not known to this system (it knows version {VERSION}).",
                     f"Version {obj['version']!r} kennt dieses System nicht (es kennt Version {VERSION}).")


def check_keep_files(c, obj, choices):
    """"keep_files" of device.json and desktop.json; CHOICES of "keep"."""
    if "keep_files" not in obj or not c.is_type(("keep_files",), obj["keep_files"], dict):
        return
    keep = obj["keep_files"]
    c.keys(("keep_files",), keep, ("keep",) + tuple(limit[0] for limit in KEEP_LIMITS), ("keep",))
    choice = c.text(("keep_files",), keep, "keep")
    if choice is not None and choice not in choices:
        names = [f"\"{name}\"" for name in choices]
        c.add(("keep_files", "keep"), f"\"keep\" is {', '.join(names[:-1])} or {names[-1]}, not \"{choice}\".",
              f"\"keep\" ist {', '.join(names[:-1])} oder {names[-1]}, nicht \"{choice}\".")
    for key, _default, low, high in KEEP_LIMITS:
        if key in keep and c.is_type(("keep_files", key), keep[key], float):
            if not low <= keep[key] <= high or keep[key] != int(keep[key]):
                c.add(("keep_files", key), f"\"{key}\" is a whole number from {low} to {high}.",
                      f"\"{key}\" ist eine ganze Zahl von {low} bis {high}.")


def check_device(c, obj):
    c.keys((), obj, ("version", "room", "number", "role", "login", "daily_restart", "keep_files", "cache", "server", "updates"), ("room", "number"))
    for key in ("cache", "server"):
        if key in obj:
            c.is_type((key,), obj[key], bool)
    role = c.text((), obj, "role")
    if role is not None and role not in ROLES:
        c.add(("role",), f"\"role\" is \"teacher\" or \"pupil\", not \"{role}\".",
              f"\"role\" ist \"teacher\" oder \"pupil\", nicht \"{role}\".")
    login = c.text((), obj, "login")
    if login is not None and login not in LOGINS:
        c.add(("login",), f"\"login\" is \"automatic\" or \"screen\", not \"{login}\".",
              f"\"login\" ist \"automatic\" oder \"screen\", nicht \"{login}\".")
    daily = c.text((), obj, "daily_restart")
    if daily is not None and daily not in DAILY_RESTARTS:
        c.add(("daily_restart",), f"\"daily_restart\" is \"school\", \"on\" or \"off\", not \"{daily}\".",
              f"\"daily_restart\" ist \"school\", \"on\" oder \"off\", nicht \"{daily}\".")
    check_keep_files(c, obj, DAILY_RESTARTS)
    updates = c.text((), obj, "updates")
    if updates is not None and updates not in UPDATE_CHANNELS and not UPDATE_VERSION.match(updates):
        c.add(("updates",), f"\"updates\" is \"stable\", \"testing\" or a version such as 2026.12.20.1, "
              f"not \"{updates}\".",
              f"\"updates\" ist \"stable\", \"testing\" oder eine Version wie 2026.12.20.1, "
              f"nicht \"{updates}\".")
    for key in ("room", "number"):
        value = c.text((), obj, key)
        if value is not None and not NAME_PART.match(value.strip().lower()):
            c.add((key,), f"\"{key}\" may only contain letters a-z and digits.",
                  f"\"{key}\" darf nur Buchstaben a-z und Ziffern enthalten.")
    room, number = obj.get("room"), obj.get("number")
    if isinstance(room, str) and isinstance(number, str) and len(room.strip()) + len(number.strip()) > 62:
        c.add((), "the device name <room>-<number> is longer than 63 characters.",
              "der Gerätename <Raum>-<Nummer> ist länger als 63 Zeichen.")


def check_network(c, obj):
    c.keys((), obj, ("version", "wifi"))
    if "wifi" not in obj or not c.is_type(("wifi",), obj["wifi"], dict):
        return
    wifi = obj["wifi"]
    c.keys(("wifi",), wifi, ("ssid", "password", "hidden"), ("ssid",))
    ssid = c.text(("wifi",), wifi, "ssid")
    if ssid is not None and len(ssid.encode()) > 32:
        c.add(("wifi", "ssid"), "the Wi-Fi name is longer than 32 bytes.", "der WLAN-Name ist länger als 32 Byte.")
    password = c.text(("wifi",), wifi, "password", empty=True)
    if password and not 8 <= len(password) <= 63:
        c.add(("wifi", "password"), "a WPA Wi-Fi password has 8 to 63 characters (\"\" for an open network).",
              "ein WPA-WLAN-Passwort hat 8 bis 63 Zeichen (\"\" für ein offenes Netz).")
    if "hidden" in wifi:
        c.is_type(("wifi", "hidden"), wifi["hidden"], bool)


def check_admin(c, obj):
    if "password_hash" in obj and "password" not in obj:
        # The form a school server hands out (server/): the hashes it holds
        # itself, never a plain password. Not for sticks.
        c.keys((), obj, ("version", "password_hash", "root_hash", "boot_hash"), ("password_hash",))
        for key in ("password_hash", "root_hash"):
            value = c.text((), obj, key)
            if value is not None and not PASSWORD_HASH.match(value):
                c.add((key,), f"\"{key}\" is not a password hash.", f"\"{key}\" ist kein Passwort-Hash.")
        value = c.text((), obj, "boot_hash")
        if value is not None and not BOOT_HASH.match(value):
            c.add(("boot_hash",), "\"boot_hash\" is not a boot menu password hash.",
                  "\"boot_hash\" ist kein Hash eines Startmenü-Passworts.")
        return
    # "password" is the admin password, "root_password" the main password. A
    # stick may hold one of them only; the installer asks for the other.
    c.keys((), obj, ("version", "password", "root_password"))
    values = {key: c.text((), obj, key) for key in ("password", "root_password")}
    if "password" not in obj and "root_password" not in obj:
        c.add((), "\"password\" is missing.", "\"password\" fehlt.")
    for key, value in values.items():
        if value == EXAMPLE_ADMIN_PASSWORD:
            c.add((key,), f"\"{key}\" is still the example value \"change-me\".",
                  f"\"{key}\" ist noch der Beispielwert \"change-me\".")
        elif value is not None and len(value) < ADMIN_PASSWORD_MIN:
            c.add((key,), f"\"{key}\" needs at least {ADMIN_PASSWORD_MIN} characters.",
                  f"\"{key}\" braucht mindestens {ADMIN_PASSWORD_MIN} Zeichen.")
    if values["password"] not in (None, EXAMPLE_ADMIN_PASSWORD) and values["password"] == values["root_password"]:
        c.add(("root_password",), "\"root_password\" is the same as \"password\".",
              "\"root_password\" ist dasselbe wie \"password\".")


def stored_network(network):
    """network.json as kept in CONFIG_DIR: without the Wi-Fi password, which
    NetworkManager keeps in its connection file (root only)."""
    stored = json.loads(json.dumps(network))
    if isinstance(stored.get("wifi"), dict):
        stored["wifi"].pop("password", None)
    return stored


def check_app_entry(c, path, entry):
    if not c.is_type(path, entry, str):
        return
    if "://" in entry:
        parts = urllib.parse.urlsplit(entry)
        if parts.scheme != "https" or not parts.hostname or not parts.path.endswith(".flatpakref"):
            c.add(path, f"\"{entry}\" is not an https:// address of a .flatpakref file.",
                  f"\"{entry}\" ist keine https://-Adresse einer .flatpakref-Datei.")
    elif not APP_ID.match(entry):
        c.add(path, f"\"{entry}\" is not a Flatpak app ID (for example org.gnome.Calculator).",
              f"\"{entry}\" ist keine Flatpak-App-ID (zum Beispiel org.gnome.Calculator).")


def check_apps(c, obj):
    c.keys((), obj, ("version", "apps", "add", "remove"))
    if "apps" in obj and ("add" in obj or "remove" in obj):
        c.add(("apps",), "\"apps\" replaces the whole list: use either \"apps\" or \"add\" and \"remove\".",
              "\"apps\" ersetzt die ganze Liste: entweder \"apps\" oder \"add\" und \"remove\" verwenden.")
    for key in ("apps", "add", "remove"):
        if key in obj and c.is_type((key,), obj[key], list):
            for index, entry in enumerate(obj[key]):
                check_app_entry(c, (key, index), entry)


def check_wallpaper_file(c, name, package_dir):
    path = os.path.join(package_dir, name)
    if not os.path.isfile(path):
        c.add(("wallpaper",), f"the picture \"{name}\" is not next to desktop.json.",
              f"das Bild \"{name}\" liegt nicht neben desktop.json.")
    elif os.path.getsize(path) > WALLPAPER_MAX_BYTES:
        c.add(("wallpaper",), f"the picture \"{name}\" is larger than 20 MB.",
              f"das Bild \"{name}\" ist größer als 20 MB.")
    else:
        with open(path, "rb") as f:
            head = f.read(8)
        if not (head.startswith(b"\xff\xd8\xff") or head.startswith(b"\x89PNG\r\n\x1a\n")):
            c.add(("wallpaper",), f"\"{name}\" is not a JPEG or PNG picture.",
                  f"\"{name}\" ist kein JPEG- oder PNG-Bild.")


def check_desktop(c, obj, package_dir=None):
    c.keys((), obj, ("version", "bookmarks", "wallpaper", "pointer", "layout", "appearance", "daily_restart", "keep_files", "account_name"))
    if "bookmarks" in obj and c.is_type(("bookmarks",), obj["bookmarks"], list):
        for index, mark in enumerate(obj["bookmarks"]):
            path = ("bookmarks", index)
            if not c.is_type(path, mark, dict):
                continue
            c.keys(path, mark, ("title", "url"), ("title", "url"))
            c.text(path, mark, "title")
            url = c.text(path, mark, "url")
            if url is not None and not re.match(r"^https?://\S+$", url):
                c.add(path + ("url",), f"\"{url}\" is not an http:// or https:// address.",
                      f"\"{url}\" ist keine http://- oder https://-Adresse.")
    name = c.text((), obj, "wallpaper")
    if name is not None:
        if "/" in name or "\\" in name or name.startswith("."):
            c.add(("wallpaper",), "\"wallpaper\" is the file name of a picture next to desktop.json, without a folder.",
                  "\"wallpaper\" ist der Dateiname eines Bildes neben desktop.json, ohne Ordner.")
        elif package_dir is not None:
            check_wallpaper_file(c, name, package_dir)
    if "pointer" in obj and c.is_type(("pointer",), obj["pointer"], dict):
        pointer = obj["pointer"]
        c.keys(("pointer",), pointer, ("touchpad_speed", "mouse_speed"))
        for key in ("touchpad_speed", "mouse_speed"):
            if key in pointer and c.is_type(("pointer", key), pointer[key], float):
                if not -1 <= pointer[key] <= 1:
                    c.add(("pointer", key), f"\"{key}\" is a number from -1.0 to 1.0.",
                          f"\"{key}\" ist eine Zahl von -1.0 bis 1.0.")
    layout = c.text((), obj, "layout")
    if layout is not None and layout not in LAYOUTS:
        c.add(("layout",), f"\"layout\" is \"taskbar\" or \"dock\", not \"{layout}\".",
              f"\"layout\" ist \"taskbar\" oder \"dock\", nicht \"{layout}\".")
    daily = c.text((), obj, "daily_restart")
    if daily is not None and daily not in SCHOOL_DAILY_RESTARTS:
        c.add(("daily_restart",), f"\"daily_restart\" is \"on\" or \"off\", not \"{daily}\".",
              f"\"daily_restart\" ist \"on\" oder \"off\", nicht \"{daily}\".")
    check_keep_files(c, obj, SCHOOL_DAILY_RESTARTS)
    shown = c.text((), obj, "account_name")
    if shown is not None and not ACCOUNT_NAME.match(shown):
        c.add(("account_name",), "\"account_name\" is a name of 1 to 40 characters without : , & and without "
              "spaces at the start or end.",
              "\"account_name\" ist ein Name aus 1 bis 40 Zeichen ohne : , & und ohne Leerzeichen am Anfang oder Ende.")
    if "appearance" in obj and c.is_type(("appearance",), obj["appearance"], dict):
        look = obj["appearance"]
        c.keys(("appearance",), look, ("style", "accent", "wallpaper"))
        style = c.text(("appearance",), look, "style")
        if style is not None and style not in STYLES:
            c.add(("appearance", "style"), f"\"style\" is \"light\" or \"dark\", not \"{style}\".",
                  f"\"style\" ist \"light\" oder \"dark\", nicht \"{style}\".")
        accent = c.text(("appearance",), look, "accent")
        if accent is not None and accent not in ACCENTS:
            c.add(("appearance", "accent"), f"\"accent\" is one of {', '.join(ACCENTS)}, not \"{accent}\".",
                  f"\"accent\" ist eine von {', '.join(ACCENTS)}, nicht \"{accent}\".")
        picture = c.text(("appearance",), look, "wallpaper")
        if picture is not None and not WALLPAPER_ID.match(picture):
            c.add(("appearance", "wallpaper"),
                  f"\"wallpaper\" is the name of a picture of the selection (for example \"beach\"), not \"{picture}\".",
                  f"\"wallpaper\" ist der Name eines Bildes der Auswahl (zum Beispiel \"beach\"), nicht \"{picture}\".")


def check_rooms(c, obj):
    """rooms.json: the rooms of the school and the printers.

    {"version": 1,
     "rooms": [{"name": "r204", "printers": ["Room-204"]}, ...],
     "printers": [{"name", "uri", "description", "location"}, ...],
     "default_printers": [...],
     "only_released_printers": true}

    Every key is optional. A room object may carry keys this image does not
    know (later versions add to rooms); they are ignored, not refused."""
    c.keys((), obj, ("version", "rooms", "printers", "default_printers", "only_released_printers"))
    if "only_released_printers" in obj:
        c.is_type(("only_released_printers",), obj["only_released_printers"], bool)
    names = []
    if "printers" in obj and c.is_type(("printers",), obj["printers"], list):
        for index, printer in enumerate(obj["printers"]):
            path = ("printers", index)
            if not c.is_type(path, printer, dict):
                continue
            c.keys(path, printer, ("name", "uri", "description", "location"), ("name", "uri"))
            name = c.text(path, printer, "name")
            if name is not None:
                if not QUEUE_NAME.match(name):
                    c.add(path + ("name",),
                          "\"name\" may only contain letters, digits, \"-\", \"_\" and \".\" (no spaces).",
                          "\"name\" darf nur Buchstaben, Ziffern, \"-\", \"_\" und \".\" enthalten (keine Leerzeichen).")
                elif name.lower() in names:
                    c.add(path + ("name",), f"the printer \"{name}\" is listed twice.",
                          f"der Drucker \"{name}\" steht doppelt in der Liste.")
                names.append(name.lower())
            uri = c.text(path, printer, "uri")
            if uri is not None:
                parts = urllib.parse.urlsplit(uri)
                if parts.scheme not in ("ipp", "ipps") or not parts.hostname:
                    c.add(path + ("uri",),
                          f"\"{uri}\" is not an ipp:// or ipps:// address (driverless printing, "
                          "for example ipp://192.168.10.25/ipp/print).",
                          f"\"{uri}\" ist keine ipp://- oder ipps://-Adresse (treiberloses Drucken, "
                          "zum Beispiel ipp://192.168.10.25/ipp/print).")
            for key in ("description", "location"):
                c.text(path, printer, key, empty=True)

    def printer_list(path, chosen):
        if not c.is_type(path, chosen, list):
            return
        for index, name in enumerate(chosen):
            if c.is_type(path + (index,), name, str) and name.lower() not in names:
                c.add(path + (index,), f"there is no printer \"{name}\" in \"printers\".",
                      f"in \"printers\" gibt es keinen Drucker \"{name}\".")

    if "rooms" in obj and c.is_type(("rooms",), obj["rooms"], list):
        rooms = []
        for index, room in enumerate(obj["rooms"]):
            path = ("rooms", index)
            if not c.is_type(path, room, dict):
                continue
            c.keys(path, room, None, ("name",))
            name = c.text(path, room, "name")
            if name is not None:
                if not NAME_PART.match(name.strip().lower()):
                    c.add(path + ("name",), f"the room \"{name}\" may only contain letters a-z and digits.",
                          f"der Raum \"{name}\" darf nur Buchstaben a-z und Ziffern enthalten.")
                elif name.strip().lower() in rooms:
                    c.add(path + ("name",), f"the room \"{name}\" is listed twice.",
                          f"der Raum \"{name}\" steht doppelt in der Liste.")
                rooms.append(name.strip().lower())
            if "printers" in room:
                printer_list(path + ("printers",), room["printers"])
    if "default_printers" in obj:
        printer_list(("default_printers",), obj["default_printers"])


def check_netdrives(c, obj):
    """netdrives.json: {"version": 1, "services": [...]}, read by "My files"
    (netdrives/goldfish-netdrives) from the stored file."""
    c.keys((), obj, ("version", "services"), ("services",))
    if "services" in obj and c.is_type(("services",), obj["services"], list):
        check_netdrive_services(c, ("services",), obj["services"])


def check_netdrive_services(c, path, services):
    """The list of services [{"name", "domain" (optional), "drives":
    [{"name", "url", "personal" (optional)}]}] at PATH. "personal": true
    marks the person's own drive, which keeps their "Darstellung" (the file
    .goldfish.json); at most one drive has it. The rules are the same as the
    check of "My files", so that a file accepted here is not refused there."""
    if not services:
        where = '"services"' if path else "the list"
        where_de = '"services"' if path else "die Liste"
        c.add(path, f"{where} is empty (leave the file out for no network drives).",
              f"{where_de} ist leer (ohne Netzlaufwerke die Datei weglassen).")
    names = []
    personal = []
    for index, service in enumerate(services):
        path_ = path + (index,)
        if not c.is_type(path_, service, dict):
            continue
        c.keys(path_, service, ("name", "domain", "drives"), ("name", "drives"))
        name = c.text(path_, service, "name")
        if name is not None:
            if name in names:
                c.add(path_ + ("name",), f"the service \"{name}\" is listed twice.",
                      f"der Dienst \"{name}\" steht doppelt in der Liste.")
            names.append(name)
        domain = c.text(path_, service, "domain")
        if domain is not None and not DOMAIN.match(domain):
            c.add(path_ + ("domain",), f"\"{domain}\" is not a domain name (letters, digits, \".\", \"-\").",
                  f"\"{domain}\" ist kein Domänenname (Buchstaben, Ziffern, \".\", \"-\").")
        if "drives" not in service or not c.is_type(path_ + ("drives",), service["drives"], list):
            continue
        if not service["drives"]:
            c.add(path_ + ("drives",), "\"drives\" is empty.", "\"drives\" ist leer.")
        for number, drive in enumerate(service["drives"]):
            dpath = path_ + ("drives", number)
            if not c.is_type(dpath, drive, dict):
                continue
            c.keys(dpath, drive, ("name", "url", "personal"), ("name", "url"))
            c.text(dpath, drive, "name")
            url = c.text(dpath, drive, "url")
            if url is not None:
                check_netdrive_url(c, dpath + ("url",), url)
            if "personal" in drive and c.is_type(dpath + ("personal",), drive["personal"], bool) and drive["personal"]:
                personal.append(dpath)
    for dpath in personal[1:]:
        c.add(dpath + ("personal",), "only one drive can be the personal one (\"personal\": true).",
              "nur ein Laufwerk kann das persönliche sein (\"personal\": true).")


def netdrive_services(data):
    """The services of netdrives.json: "services" of the object, or the
    file itself if it is a bare list (the form before "version" 1, still
    accepted). [] for None."""
    if isinstance(data, list):
        return data
    return (data or {}).get("services", [])


def netdrive_url_lower_host(url):
    """URL with its server's name in lower case (the rest as written): "My
    files" names a drive in Files by the exact address gvfs mounts, and
    gvfs keeps a WebDAV server's name as written."""
    scheme, sep, rest = url.partition("://")
    if not sep:
        return url
    host, slash, path = rest.partition("/")
    return scheme + sep + host.lower() + slash + path


def normalized_netdrives(data):
    """netdrives.json with the servers' names in lower case."""
    for service in netdrive_services(data):
        for drive in service.get("drives", []) if isinstance(service, dict) else []:
            if isinstance(drive, dict) and isinstance(drive.get("url"), str):
                drive["url"] = netdrive_url_lower_host(drive["url"])
    return data


def check_netdrive_url(c, path, url):
    without_placeholder = url.replace("{user}", "")
    if re.search(r"\s", url):
        c.add(path, f"\"{url}\" contains a space (write it as %20).",
              f"\"{url}\" enthält ein Leerzeichen (als %20 schreiben).")
        return
    if "{" in without_placeholder or "}" in without_placeholder:
        c.add(path, f"\"{url}\": only the placeholder {{user}} is allowed.",
              f"\"{url}\": nur der Platzhalter {{user}} ist erlaubt.")
        return
    parts = urllib.parse.urlsplit(url.replace("{user}", "user"))
    try:
        port_ok = parts.port is None or parts.port >= 0
    except ValueError:
        port_ok = False
    if parts.scheme not in ("smb", "dav", "davs") or not parts.hostname:
        c.add(path, f"\"{url}\" is not an smb://, dav:// or davs:// address with a server.",
              f"\"{url}\" ist keine smb://-, dav://- oder davs://-Adresse mit Server.")
    elif "@" in parts.netloc:
        c.add(path, f"\"{url}\" contains a user name (use {{user}} in the path).",
              f"\"{url}\" enthält einen Benutzernamen ({{user}} im Pfad verwenden).")
    elif parts.query or parts.fragment:
        c.add(path, f"\"{url}\" must not contain ? or #.",
              f"\"{url}\" darf kein ? und kein # enthalten.")
    elif not port_ok:
        c.add(path, f"\"{url}\": the port is not a number.",
              f"\"{url}\": der Port ist keine Zahl.")


# --- classroom.json: the school's key -------------------------------------------------

KEY_BEGIN = "-----BEGIN OPENSSH PRIVATE KEY-----"
KEY_END = "-----END OPENSSH PRIVATE KEY-----"


class KeyFormatError(ValueError):
    def __init__(self, english, german):
        super().__init__(english)
        self.english, self.german = english, german


def _ssh_string(data, pos):
    """One string of the SSH wire format (RFC 4251): uint32 length, bytes."""
    if pos + 4 > len(data):
        raise KeyFormatError("the key is cut off.", "der Schlüssel ist abgeschnitten.")
    length = int.from_bytes(data[pos:pos + 4], "big")
    if pos + 4 + length > len(data):
        raise KeyFormatError("the key is cut off.", "der Schlüssel ist abgeschnitten.")
    return data[pos + 4:pos + 4 + length], pos + 4 + length


def parse_school_key(text):
    """The public key blob of an OpenSSH private key (the format of
    ssh-keygen, PROTOCOL.key of OpenSSH) that is an Ed25519 key without
    passphrase. Only the structure is read, nothing is computed: whether the
    key works is up to OpenSSH. Raises KeyFormatError."""
    lines = [line.strip() for line in text.replace("\r\n", "\n").strip().split("\n")]
    if len(lines) < 3 or lines[0] != KEY_BEGIN or lines[-1] != KEY_END:
        raise KeyFormatError(f"the key must start with {KEY_BEGIN} and end with {KEY_END}.",
                             f"der Schlüssel muss mit {KEY_BEGIN} beginnen und mit {KEY_END} enden.")
    body = "".join(lines[1:-1])
    if not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", body) or len(body) % 4:
        raise KeyFormatError("the key contains characters that do not belong to it (copied completely?).",
                             "der Schlüssel enthält Zeichen, die nicht dazugehören (vollständig kopiert?).")
    data = base64.b64decode(body)
    magic = b"openssh-key-v1\0"
    if not data.startswith(magic):
        raise KeyFormatError("this is not an OpenSSH private key.", "das ist kein privater OpenSSH-Schlüssel.")
    cipher, pos = _ssh_string(data, len(magic))
    kdf, pos = _ssh_string(data, pos)
    _kdf_options, pos = _ssh_string(data, pos)
    if cipher != b"none" or kdf != b"none":
        raise KeyFormatError("the key is protected with a passphrase. Create it without one "
                             "(the configuration editor does, or ssh-keygen -N \"\").",
                             "der Schlüssel ist mit einer Passphrase geschützt. Bitte ohne erzeugen "
                             "(der Konfigurationseditor tut das, oder ssh-keygen -N \"\").")
    if data[pos:pos + 4] != b"\0\0\0\1":
        raise KeyFormatError("the file must hold exactly one key.", "die Datei muss genau einen Schlüssel enthalten.")
    public, pos = _ssh_string(data, pos + 4)
    private, pos = _ssh_string(data, pos)
    key_type, rest = _ssh_string(public, 0)
    if key_type != b"ssh-ed25519":
        raise KeyFormatError("the key is not an Ed25519 key (ssh-keygen -t ed25519).",
                             "der Schlüssel ist kein Ed25519-Schlüssel (ssh-keygen -t ed25519).")
    point, _ = _ssh_string(public, rest)
    if len(point) != 32 or pos != len(data):
        raise KeyFormatError("the key is damaged.", "der Schlüssel ist beschädigt.")
    if len(private) < 8 or private[:4] != private[4:8]:
        raise KeyFormatError("the key is damaged.", "der Schlüssel ist beschädigt.")
    inner_type, ipos = _ssh_string(private, 8)
    inner_point, ipos = _ssh_string(private, ipos)
    secret, ipos = _ssh_string(private, ipos)
    if inner_type != b"ssh-ed25519" or inner_point != point or len(secret) != 64 or secret[32:] != point:
        raise KeyFormatError("the key is damaged.", "der Schlüssel ist beschädigt.")
    return public


def parse_locked_key(text):
    """The public key blob of an Ed25519 key encrypted with a passphrase, as
    ssh-keygen -p writes it (goldfish_school_key). Raises KeyFormatError."""
    damaged = KeyFormatError("the encrypted key is damaged.", "der verschlüsselte Schlüssel ist beschädigt.")
    lines = [line.strip() for line in text.strip().splitlines()]
    if len(lines) < 3 or lines[0] != KEY_BEGIN or lines[-1] != KEY_END:
        raise damaged
    try:
        data = base64.b64decode("".join(lines[1:-1]), validate=True)
    except ValueError:
        raise damaged from None
    magic = b"openssh-key-v1\0"
    if not data.startswith(magic):
        raise damaged
    cipher, pos = _ssh_string(data, len(magic))
    kdf, pos = _ssh_string(data, pos)
    options, pos = _ssh_string(data, pos)
    if cipher != b"aes256-ctr" or kdf != b"bcrypt":
        raise KeyFormatError("the key is not encrypted.", "der Schlüssel ist nicht verschlüsselt.")
    _salt, rounds = _ssh_string(options, 0)
    # The upper limit: opening it must not keep the device busy for minutes.
    if len(options) != rounds + 4 or not 16 <= int.from_bytes(options[rounds:], "big") <= 1000 \
            or data[pos:pos + 4] != b"\0\0\0\1":
        raise damaged
    public, pos = _ssh_string(data, pos + 4)
    _private, pos = _ssh_string(data, pos)
    key_type, rest = _ssh_string(public, 0)
    if key_type != b"ssh-ed25519" or len(_ssh_string(public, rest)[0]) != 32 or pos != len(data):
        raise damaged
    return public


def parse_public_key(text):
    """The blob of a public Ed25519 key "ssh-ed25519 AAAA..."."""
    parts = text.split()
    damaged = KeyFormatError("this is not a public Ed25519 key.", "das ist kein öffentlicher Ed25519-Schlüssel.")
    if len(parts) < 2 or parts[0] != "ssh-ed25519":
        raise damaged
    try:
        blob = base64.b64decode(parts[1], validate=True)
        key_type, pos = _ssh_string(blob, 0)
        point, pos = _ssh_string(blob, pos)
    except ValueError:      # also KeyFormatError
        raise damaged from None
    if key_type != b"ssh-ed25519" or len(point) != 32 or pos != len(blob):
        raise damaged
    return blob


def key_text(text):
    """A key file as OpenSSH writes it: LF line ends and a final one."""
    return "\n".join(line.strip() for line in text.strip().splitlines()) + "\n"


def school_public_key(text, comment="goldfish-classroom"):
    """The public key line ("ssh-ed25519 AAAA... comment") of the school's key."""
    return f"ssh-ed25519 {base64.b64encode(parse_school_key(text)).decode()} {comment}"


def school_key_fingerprint(text):
    """The fingerprint as ssh-keygen -l shows it (SHA256:...)."""
    return _fingerprint(parse_school_key(text))


def public_key_fingerprint(text):
    return _fingerprint(parse_public_key(text))


def _fingerprint(blob):
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


def check_classroom(c, obj):
    if "school_public_key" in obj:
        # The form a device stores and a school server hands out (see
        # goldfish_school_key). Not for sticks.
        c.keys((), obj, ("version", "school_public_key", "locked_key", "private_key"),
               ("school_public_key",))
        blobs = set()
        for name, parse_key in (("school_public_key", parse_public_key), ("locked_key", parse_locked_key),
                                ("private_key", parse_school_key)):
            value = c.text((), obj, name)
            if value is None:
                continue
            try:
                blobs.add(parse_key(value))
            except KeyFormatError as error:
                c.add((name,), f"\"{name}\": {error.english}", f"\"{name}\": {error.german}")
        if len(blobs) > 1:
            c.add(("school_public_key",), "the parts belong to different keys.",
                  "die Teile gehören zu verschiedenen Schlüsseln.")
        return
    c.keys((), obj, ("version", "private_key"), ("private_key",))
    key = c.text((), obj, "private_key")
    if key is not None and key.strip() == EXAMPLE_SCHOOL_KEY:
        c.add(("private_key",), "\"private_key\" is still the example value. Generate the school key "
              "with the configuration editor (\"Generate key\").",
              "\"private_key\" ist noch der Beispielwert. Den Schulschlüssel mit dem "
              "Konfigurationseditor erzeugen (\"Schlüssel erzeugen\").")
    elif key is not None:
        try:
            parse_school_key(key)
        except KeyFormatError as error:
            c.add(("private_key",), f"\"private_key\": {error.english}", f"\"private_key\": {error.german}")


def check_server(c, obj):
    c.keys((), obj, ("version", "key", "server"), ("key",))
    key = c.text((), obj, "key")
    if key is not None and key.strip() == EXAMPLE_SCHOOL_KEY:
        c.add(("key",), "\"key\" is still the example value. Generate the school's pairing key "
              "with the configuration editor (\"Generate key\").",
              "\"key\" ist noch der Beispielwert. Den Verbindungsschlüssel der Schule mit dem "
              "Konfigurationseditor erzeugen (\"Schlüssel erzeugen\").")
    elif key is not None and not PAIRING_KEY.match(key.strip()):
        c.add(("key",), "\"key\" is the school's pairing key: 32 random bytes in base64 (44 characters), "
              "from the configuration editor or \"openssl rand -base64 32\".",
              "\"key\" ist der Verbindungsschlüssel der Schule: 32 Zufallsbytes in Base64 (44 Zeichen), "
              "aus dem Konfigurationseditor oder von \"openssl rand -base64 32\".")
    server = c.text((), obj, "server")
    if server is not None and not SERVER_NAME.match(server.strip().lower()):
        c.add(("server",), "\"server\" is the device name of the school server, for example r12-01.",
              "\"server\" ist der Gerätename des Schulservers, zum Beispiel r12-01.")


def server_name(server):
    """The school server's device name of server.json, lower case, or ""."""
    return str((server or {}).get("server", "")).strip().lower()


CHECKS = {"device": check_device, "network": check_network, "admin": check_admin,
          "apps": check_apps, "rooms": check_rooms, "netdrives": check_netdrives,
          "classroom": check_classroom, "server": check_server}


def check_document(topic, doc, package_dir=None):
    """The problems of one parsed file."""
    c = Checker(doc)
    if topic == "netdrives" and isinstance(doc.data, list):
        # The form before "version" 1: the list of services alone.
        check_netdrive_services(c, (), doc.data)
    elif c.is_type((), doc.data, dict):
        c.version(doc.data)
        if topic == "desktop":
            check_desktop(c, doc.data, package_dir)
        else:
            CHECKS[topic](c, doc.data)
    return c.problems


# --- Packages -------------------------------------------------------------------------

def package_file(directory, topic):
    """The path of TOPIC's file in DIRECTORY, or None. Windows hides known
    extensions, so a file a user named "device.json" may really be
    "device.json.txt"; that is accepted too. Upper and lower case do not
    matter (FAT does not tell them apart either)."""
    wanted = (f"{topic}.json", f"{topic}.json.txt")
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return None
    for want in wanted:
        for name in names:
            if name.lower() == want and os.path.isfile(os.path.join(directory, name)):
                return os.path.join(directory, name)
    return None


def read_package(directory, topics=TOPICS):
    """{topic: data} of the files in DIRECTORY, checked. Raises ConfigError
    with every problem of every file."""
    package, problems = {}, []
    for topic in topics:
        path = package_file(directory, topic)
        if path is None:
            continue
        try:
            with open(path, "rb") as f:
                doc = parse(os.path.basename(path), f.read())
        except ConfigError as error:
            problems += error.problems
            continue
        found = check_document(topic, doc, directory)
        if found:
            problems += found
        else:
            package[topic] = normalized_netdrives(doc.data) if topic == "netdrives" else doc.data
    if problems:
        raise ConfigError(problems)
    return package


def check_data(topic, data, package_dir=None):
    """Checks data that did not come from a file (Device setup). Raises
    ConfigError."""
    doc = Document(f"{topic}.json", data, _lines_of_values(json.dumps(data, indent=2)))
    problems = check_document(topic, doc, package_dir)
    if problems:
        raise ConfigError(problems)


def dumps(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def write_file(path, data, mode=0o644):
    """Write DATA as JSON with MODE, atomically."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(dumps(data))
    os.chmod(path + ".new", mode)
    os.replace(path + ".new", path)


# --- The applied configuration on the device ------------------------------------------

def load_applied(topic, config_dir=CONFIG_DIR):
    """The applied file of TOPIC as data, or None (missing or unreadable).
    The secret files may be encrypted with the device's TPM
    (goldfish_secrets)."""
    path = os.path.join(config_dir, f"{topic}.json")
    try:
        if topic in SECRET_TOPICS:
            import goldfish_secrets
            text = goldfish_secrets.read(path)
            if text is None:
                return None
        else:
            with open(path, "rb") as f:
                text = f.read()
        return parse(f"{topic}.json", text).data
    except (OSError, ConfigError):
        return None


def write_secret_file(path, data):
    """Write DATA as JSON for root only: encrypted with the device's TPM
    where it has one (goldfish_secrets), otherwise plain with mode 0600."""
    import goldfish_secrets
    return goldfish_secrets.write(path, dumps(data).encode(), 0o600)


def device_room(config_dir=CONFIG_DIR):
    device = load_applied("device", config_dir) or {}
    return str(device.get("room", "")).strip().lower()


def device_role(config_dir=CONFIG_DIR):
    """"teacher" for the teacher PC of a room, otherwise "pupil"."""
    device = load_applied("device", config_dir) or {}
    return "teacher" if device.get("role") == "teacher" else "pupil"


def effective_roles(device, server):
    """The roles of a device from its device.json and server.json: an
    explicit "server" or "cache" (true or false, set in Device setup) wins;
    otherwise the device named "server" in server.json is the school
    server. SERVER is None where server.json is missing (or not readable:
    it is root's)."""
    device, server = device or {}, server or {}
    room = str(device.get("room", "")).strip().lower()
    number = str(device.get("number", "")).strip().lower()
    rule_server = bool(room) and server_name(server) == f"{room}-{number}"
    roles = {"rule_server": rule_server}
    roles["server"] = device["server"] if isinstance(device.get("server"), bool) else rule_server
    roles["cache"] = device.get("cache") is True
    return roles


def device_login(config_dir=CONFIG_DIR):
    """What the device shows at the start: "automatic" (default) or "screen"."""
    device = load_applied("device", config_dir) or {}
    return "screen" if device.get("login") == "screen" else "automatic"


def default_account_name(locale_conf=LOCALE_CONF):
    """The name of the shared account without "account_name": in the language of
    the system."""
    try:
        with open(locale_conf, encoding="utf-8") as f:
            for line in f:
                key, _, value = line.strip().partition("=")
                if key == "LANG":
                    return "Gast" if re.match(r"de(?![a-z])", value.strip("\"'")) else "Guest"
    except (OSError, UnicodeDecodeError):
        pass
    return "Guest"


def account_name(config_dir=CONFIG_DIR, locale_conf=LOCALE_CONF):
    """The name of the shared account on the screen (goldfish-reset-home sets it)."""
    name = (load_applied("desktop", config_dir) or {}).get("account_name")
    return name if isinstance(name, str) and ACCOUNT_NAME.match(name) else default_account_name(locale_conf)


def school_daily_restart(config_dir=CONFIG_DIR):
    """Whether this device restarts for a new day if it has no value of its
    own: what the school says in desktop.json, off without it. The school
    server itself does not follow it: the others need it."""
    roles = effective_roles(load_applied("device", config_dir), load_applied("server", config_dir))
    return not roles["server"] and (load_applied("desktop", config_dir) or {}).get("daily_restart") == "on"


def device_daily_restart(config_dir=CONFIG_DIR):
    """Whether the device restarts instead of going on with the session of an
    earlier day (goldfish-day)."""
    own = (load_applied("device", config_dir) or {}).get("daily_restart")
    return own == "on" if own in ("on", "off") else school_daily_restart(config_dir)


def keep_files_values(value):
    """An object "keep_files" as {"keep": bool, and every limit}, with the
    defaults for what it does not say."""
    value = value if isinstance(value, dict) else {}
    result = {"keep": value.get("keep") == "on"}
    for key, default, low, high in KEEP_LIMITS:
        number = value.get(key)
        valid = isinstance(number, (int, float)) and not isinstance(number, bool) and low <= number <= high
        result[key] = int(number) if valid else default
    return result


def own_keep_files(config_dir=CONFIG_DIR):
    """What the device's own "keep_files" chooses: "school" (default), "on" or "off"."""
    own = (load_applied("device", config_dir) or {}).get("keep_files")
    choice = own.get("keep") if isinstance(own, dict) else None
    return choice if choice in ("on", "off") else "school"


def school_keep_files(config_dir=CONFIG_DIR):
    return keep_files_values((load_applied("desktop", config_dir) or {}).get("keep_files"))


def keep_files(config_dir=CONFIG_DIR):
    """Whether files of the shared account are kept, and the limits: the
    device's own setting, otherwise the school's, otherwise off."""
    if own_keep_files(config_dir) == "school":
        return school_keep_files(config_dir)
    return keep_files_values((load_applied("device", config_dir) or {}).get("keep_files"))


def device_layout(config_dir=CONFIG_DIR):
    """The desktop layout of this device (desktop.json "layout"): "taskbar"
    (default) or "dock"."""
    layout = (load_applied("desktop", config_dir) or {}).get("layout")
    return layout if layout in LAYOUTS else LAYOUTS[0]


def layout_keyfile(layout, layouts_dir=LAYOUTS_DIR):
    """The dconf settings of a desktop layout ("taskbar" or "dock") as the
    text of a dconf keyfile: the extensions, window buttons, hot corner,
    scroll direction and the tiling popup. Both layouts set the same
    keys, so either one replaces the other when it is put into a dconf
    database ahead of the other (goldfish-apply-setup --boot writes the
    device's into goldfish-layout; an account's own choice can go into a
    database before it). Raises ValueError for an unknown layout."""
    if layout not in LAYOUTS:
        raise ValueError(f"unknown layout {layout!r}")
    with open(os.path.join(layouts_dir, layout), encoding="utf-8") as f:
        return f.read()


def _layout_extensions_line(text):
    """The line number and the list of [org/gnome/shell] enabled-extensions
    in the text of a layout's keyfile."""
    group = None
    for number, line in enumerate(text.splitlines()):
        line = line.strip()
        if line.startswith("["):
            group = line.strip("[]").strip("/")
        elif group == "org/gnome/shell" and line.split("=", 1)[0].strip() == "enabled-extensions":
            value = line.split("=", 1)[1].strip()
            if value.startswith("@as "):
                value = value[4:]
            extensions = ast.literal_eval(value)
            if not isinstance(extensions, list) or not all(isinstance(u, str) for u in extensions):
                raise ValueError("enabled-extensions is not a list of strings")
            return number, extensions
    raise ValueError("the layout names no enabled-extensions")


def layout_extensions(layout, layouts_dir=LAYOUTS_DIR):
    """The GNOME Shell extensions a layout turns on, in its order."""
    return _layout_extensions_line(layout_keyfile(layout, layouts_dir))[1]


def layout_values(layout, layouts_dir=LAYOUTS_DIR):
    """The dconf keys of a layout and their values as text:
    [("/org/gnome/shell/enabled-extensions", "['...']"), ...]."""
    values, group = [], None
    for line in layout_keyfile(layout, layouts_dir).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            group = line.strip("[]").strip("/")
        elif group and "=" in line:
            key, value = line.split("=", 1)
            values.append((f"/{group}/{key.strip()}", value.strip()))
    return values


def layout_switch_keyfile(layout, layouts_dir=LAYOUTS_DIR):
    """The first of the two steps that switch a running session to LAYOUT:
    its keyfile with only the extensions that all layouts share, so GNOME
    Shell turns the old layout's own extensions off. Once they are off,
    layout_keyfile, the second step, turns the new layout's on. (GNOME
    Shell 51 also turns removed extensions off before new ones on within
    one change; the two steps let the caller wait for each and do not
    depend on that.)"""
    text = layout_keyfile(layout, layouts_dir)
    number, own = _layout_extensions_line(text)
    others = [layout_extensions(other, layouts_dir) for other in LAYOUTS]
    shared = [uuid for uuid in own if all(uuid in extensions for extensions in others)]
    lines = text.splitlines()
    lines[number] = "enabled-extensions=" + ("[" + ", ".join(f"'{uuid}'" for uuid in shared) + "]"
                                             if shared else "@as []")
    return "\n".join(lines) + "\n"


def booted_layout(path=BOOTED_LAYOUT):
    """The layout of the database goldfish-layout, as goldfish-apply-setup
    --boot wrote it at this start (desktop.json may name another one from
    the next start): what a session shows without an account's own choice."""
    try:
        with open(path, encoding="utf-8") as f:
            layout = f.read().strip()
    except OSError:
        return LAYOUTS[0]
    return layout if layout in LAYOUTS else LAYOUTS[0]


def image_app_entries(path=IMAGE_APP_LIST):
    """The image's app list (config/flatpaks.list)."""
    entries = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if line and line not in entries:
                    entries.append(line)
    except FileNotFoundError:
        pass
    return entries


def effective_app_entries(apps=None, image_list=IMAGE_APP_LIST):
    """(the app list a device installs, where it comes from: "image",
    "apps.json" or "apps.json+image"). APPS: the data of apps.json, or None
    for the image's list."""
    default = image_app_entries(image_list)
    if not apps:
        return default, "image"
    if "apps" in apps:
        return list(dict.fromkeys(apps["apps"])), "apps.json"
    remove = set(apps.get("remove", []))
    entries = [e for e in default if e not in remove]
    for entry in apps.get("add", []):
        if entry not in entries:
            entries.append(entry)
    return entries, "apps.json+image"


def room_names(rooms):
    """The room names of rooms.json (lower case, in order)."""
    return [r["name"].strip().lower() for r in (rooms or {}).get("rooms", [])]


def printers_from_rooms(rooms):
    """True if rooms.json lists printers, or says "only_released_printers":
    then the device uses only those of its room (none in a room without
    printers; none at all while the list is empty) and automatic discovery
    is off. A rooms.json with rooms only leaves discovery on."""
    return bool(rooms and (rooms.get("printers") or rooms.get("only_released_printers") is True))


def printers_for_room(rooms, room):
    """The printers (dicts) of rooms.json for ROOM, in order: the first one
    becomes the default printer. A room that is not in "rooms" gets
    "default_printers" (none if there are none)."""
    if not rooms:
        return []
    by_name = {p["name"].lower(): p for p in rooms.get("printers", [])}
    chosen = rooms.get("default_printers", [])
    for entry in rooms.get("rooms", []):
        if entry["name"].strip().lower() == room.strip().lower():
            chosen = entry.get("printers", [])
            break
    return [by_name[name.lower()] for name in chosen if name.lower() in by_name]


# --- Version 1 settings (goldfish.env) ---------------------------------------------------

def package_from_env(settings, wallpaper=None):
    """{topic: data} from the KEY=value settings of version 1: goldfish.env
    of an older installer stick, or /etc/goldfish/device.env of a device
    installed before version 2 (one-time migration). WALLPAPER: the file
    name of the device's own wallpaper, if it has one. WIFI_SSID="" (remove
    the Wi-Fi) gives a network.json without "wifi". The result is checked
    like any package by the caller."""
    package = {}
    if "ROOM" in settings or "NUMBER" in settings:
        package["device"] = {"version": VERSION, "room": settings.get("ROOM", "").strip().lower(),
                             "number": settings.get("NUMBER", "").strip().lower()}
    if "WIFI_SSID" in settings:
        network = {"version": VERSION}
        if settings["WIFI_SSID"]:
            network["wifi"] = {"ssid": settings["WIFI_SSID"]}
            hidden = settings.get("WIFI_HIDDEN", "").strip().lower()
            if hidden in ("yes", "no"):
                network["wifi"]["hidden"] = hidden == "yes"
            if "WIFI_PASSWORD" in settings:
                network["wifi"]["password"] = settings["WIFI_PASSWORD"]
        package["network"] = network
    if settings.get("ADMIN_PASSWORD"):
        package["admin"] = {"version": VERSION, "password": settings["ADMIN_PASSWORD"]}
    desktop = {"version": VERSION}
    if settings.get("BOOKMARKS"):
        marks = []
        for entry in settings["BOOKMARKS"].split(";"):
            if entry.strip():
                title, _, url = (part.strip() for part in entry.strip().partition("|"))
                marks.append({"title": title, "url": url})
        desktop["bookmarks"] = marks
    if wallpaper:
        desktop["wallpaper"] = wallpaper
    if len(desktop) > 1:
        package["desktop"] = desktop
    return package
