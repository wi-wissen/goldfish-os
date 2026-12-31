"""Accounts, groups and folders of the school server (stage S4 of the
school server in docs/SPEC.md). Used by goldfish-server (root) only: the
store, usernames, first passwords, the CSV import with its preview, the
Samba configuration (sambacc JSON) and the folders on disk.

Store: /var/lib/goldfish-server/accounts.json, root only, written
atomically. It holds no plain password except the first passwords, which
are made to be printed and said aloud (docs/SPEC.md); an own password is
kept as a crypt hash (yescrypt, the server's own check) and as the NT hash
Samba needs (sambacc "nt_hash").

    {"version": 1,
     "pattern": "{vorname}.{nachname}",       the username pattern
     "school_write": "teachers",              the school folder: "all" or "teachers"
     "next_uid": 200000, "next_gid": 300100,  never reused
     "accounts": [{"id", "external_id", "source", "username", "first_name",
                   "last_name", "role", "groups": [group ids], "uid",
                   "password_hash", "nt_hash", "first_password",
                   "first_expires", "created", "deleted"}],
     "groups": [{"id", "external_id", "source", "name", "kind", "share",
                 "folder", "write", "gid"}]}

Identity is the internal "id" (random), never the username; "external_id"
is the id an import delivers (the "id" column of a CSV file; beste.schule's
id in stage S6, with "source": "beste.schule"). A username is made once
from the pattern and never rebuilt.

Roles: "pupil" (Schüler:in), "teacher" (Lehrer:in), "admin" (Admin). An
admin account has a teacher's rights on the folders. Group kinds: "class"
(the class of a pupil, from an import's "klasse") and "group".
"""

import csv
import io
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import unicodedata
from datetime import datetime, timedelta, timezone

from goldfish_server import csv_cell, csv_value

STATE_DIR = "/var/lib/goldfish-server"
STORE = STATE_DIR + "/accounts.json"
AUDIT_LOG = STATE_DIR + "/audit.log"            # root only: resets, opened folders, deletions
SAMBA_DIR = STATE_DIR + "/samba"                # root only: config.json for sambacc
SAMBA_CONFIG = SAMBA_DIR + "/config.json"
USAGE = STATE_DIR + "/usage.json"               # root only: the last scan of the folders
DATA = "/var/srv/goldfish"                      # the folders, /data in the Samba container
WORDS = "/usr/share/goldfish-server/nouns-de.txt"

ROLES = ("pupil", "teacher", "admin")
ROLE_NAMES = {"pupil": "Schüler:in", "teacher": "Lehrer:in", "admin": "Admin"}
WRITE = ("all", "teachers")
TRASH = "geloescht"                             # folders of deleted groups, until purge()
KIND_NAMES = {"class": "Klasse", "group": "Gruppe"}
MISSING = ("keep", "lock", "delete")             # accounts no longer in an import's source
FIRST_UID, FIRST_GID = 200000, 300100
GID_ALL, GID_TEACHERS = 300000, 300001          # Samba groups gf-alle and gf-lehrer
MIN_PASSWORD = 8
KEEP_DELETED_DAYS = 30
FREE_LIMIT = 5 * 1024 ** 3                      # below this, all shares are read-only
SCHOOL_SHARE = "schule"
# Names the username of an account and the share of a group may not take.
RESERVED = {SCHOOL_SHARE, "homes", "global", "printers", "ipc$", "admin", "root", "guest", "gast"}


class AccountError(Exception):
    """A refused change, with a German text for the app."""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_time(text):
    try:
        return datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def next_midnight():
    """The coming midnight of the server's local time, as UTC ISO text."""
    local = datetime.now().astimezone()
    midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(timezone.utc).isoformat(timespec="seconds")


# --- Usernames --------------------------------------------------------------------------

def name_part(text):
    """One part of a username: lower case; ä, ö, ü -> ae, oe, ue, ß -> ss;
    other accents stripped (NFKD, combining marks removed); every other
    character that is not a-z or 0-9 becomes a hyphen; runs of hyphens
    become one; no hyphen at the start or end."""
    text = (text or "").strip().lower()
    for old, new in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(old, new)
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9]", "-", text)
    return re.sub(r"-+", "-", text).strip("-")


def check_pattern(pattern):
    if not isinstance(pattern, str) or not pattern.strip() or len(pattern) > 60:
        raise AccountError("Das Muster ist leer oder zu lang.")
    rest = re.sub(r"\{(vorname|nachname|v)\}", "", pattern)
    if "{" in rest or "}" in rest:
        raise AccountError("Erlaubt sind nur {vorname}, {nachname} und {v}.")
    if not re.search(r"\{(vorname|nachname|v)\}", pattern):
        raise AccountError("Das Muster braucht {vorname}, {nachname} oder {v}.")
    if re.search(r"[^a-z0-9.\-_{}]", rest):
        raise AccountError("Außer den Platzhaltern sind nur a–z, 0–9, Punkt, Bindestrich und Unterstrich erlaubt.")
    return pattern


def build_username(pattern, first, last, taken):
    """The username from the pattern; on a collision the lowest free number
    from 2 on is appended (anna.schmidt2). TAKEN: a set of names in use."""
    vorname, nachname = name_part(first), name_part(last)
    base = pattern.replace("{vorname}", vorname).replace("{nachname}", nachname) \
        .replace("{v}", vorname[:1])
    base = re.sub(r"([.\-_])[.\-_]+", r"\1", base).strip(".-_")[:48] or "konto"
    name, number = base, 2
    while name in taken or name in RESERVED:
        name = f"{base}{number}"
        number += 1
    return name


def share_name(group_name, taken):
    base = name_part(group_name)[:40] or "gruppe"
    name, number = base, 2
    while name in taken or name in RESERVED:
        name = f"{base}-{number}"
        number += 1
    return name


def dir_name(group_name, taken):
    """The folder of a group (on the disk, and the name of its drive on a
    device): the group's name, unique ignoring case. TAKEN: the casefolded
    folder names there are; a folder that is there keeps its name, the later
    group gets an underscore appended ("Chor_", then "Chor__"). Characters a
    folder or a Windows share cannot have become a hyphen."""
    name = "".join("-" if c in '/\\:*?"<>|' else c for c in group_name).strip(" .") or "Gruppe"
    while name.casefold() in taken:
        name += "_"
    return name


def external_order(item):
    """Source groups in the order of their ids (numbers as numbers)."""
    external = item["external_id"]
    return (0, int(external), "") if external.isdigit() else (1, 0, external)


def folder_order(item):
    """The order in which groups that arrive together get their folder
    names: a name all in lower case first (it keeps the plain name, the one
    with capitals gets the underscore), then the lower id."""
    return (item["name"] != item["name"].lower(),) + external_order(item)


# --- Passwords ----------------------------------------------------------------------------

def _libcrypt():
    import ctypes
    import ctypes.util
    lib = ctypes.CDLL(ctypes.util.find_library("crypt") or "libcrypt.so.2", use_errno=True)
    lib.crypt.restype = ctypes.c_char_p
    lib.crypt.argtypes = (ctypes.c_char_p, ctypes.c_char_p)
    lib.crypt_gensalt.restype = ctypes.c_char_p
    lib.crypt_gensalt.argtypes = (ctypes.c_char_p, ctypes.c_ulong, ctypes.c_char_p, ctypes.c_int)
    return lib


_crypt = None


def _crypt_lib():
    global _crypt
    if _crypt is None:
        _crypt = _libcrypt()
    return _crypt


def hash_password(password):
    """A yescrypt hash (libxcrypt), as /etc/shadow has."""
    lib = _crypt_lib()
    salt = lib.crypt_gensalt(b"$y$", 0, None, 0)
    result = lib.crypt(password.encode(), salt)
    if not result or not result.startswith(b"$y$"):
        raise OSError("crypt failed")
    return result.decode()


def password_matches(password, stored):
    import hmac
    if not stored or not isinstance(password, str) or not password or len(password) > 1024:
        return False
    result = _crypt_lib().crypt(password.encode(), stored.encode())
    return result is not None and hmac.compare_digest(result, stored.encode())


def nt_hash(password):
    """The NT hash Samba keeps (MD4 of the UTF-16LE password), computed by
    OpenSSL's legacy provider; the password goes in on stdin, never on a
    command line."""
    result = subprocess.run(["openssl", "dgst", "-md4", "-provider", "legacy", "-provider", "default", "-r"],
                            input=password.encode("utf-16-le"), capture_output=True, check=True, timeout=20)
    digest = result.stdout.decode().split()[0]
    if not re.fullmatch(r"[0-9a-f]{32}", digest):
        raise OSError("openssl md4 failed")
    return digest.upper()


def check_new_password(password):
    if not isinstance(password, str) or len(password) < MIN_PASSWORD:
        raise AccountError("Mindestens 8 Zeichen.")
    if len(password) > 256 or any(not c.isprintable() for c in password):
        raise AccountError("Das Passwort enthält ungültige Zeichen.")


_words = None


def first_password(words_file=None):
    """Exactly one German noun from the shipped word list (server/words/)."""
    global _words
    if _words is None:
        with open(words_file or WORDS, encoding="utf-8") as f:
            _words = [w.strip() for w in f if w.strip() and not w.startswith("#")]
    return secrets.choice(_words)


# --- CSV ----------------------------------------------------------------------------------

ROLE_WORDS = {"schueler": "pupil", "schuelerin": "pupil", "schueler-in": "pupil", "pupil": "pupil",
              "student": "pupil", "s": "pupil", "lehrer": "teacher", "lehrerin": "teacher",
              "lehrer-in": "teacher", "teacher": "teacher", "l": "teacher", "admin": "admin"}
CSV_COLUMNS = ("id", "vorname", "nachname", "rolle", "klasse", "gruppen", "benutzername")


def parse_csv(text):
    """The rows of an import file: [{"external_id", "first_name", "last_name",
    "role", "class", "groups": [names], "line"}]. Columns (German header,
    any order, ";" or "," as separator): vorname, nachname, rolle; optional
    id, klasse, gruppen (separated by commas or spaces), benutzername
    (ignored; an export carries it). Raises AccountError with the line."""
    text = text.lstrip("\ufeff")
    lines = text.splitlines()
    if not lines:
        raise AccountError("Die Datei ist leer.")
    separator = ";" if lines[0].count(";") >= lines[0].count(",") else ","
    reader = csv.reader(lines, delimiter=separator)
    header = [name_part(h) for h in next(reader)]
    for needed in ("vorname", "nachname", "rolle"):
        if needed not in header:
            raise AccountError(f"Die Spalte „{needed}“ fehlt.")
    rows, seen = [], set()
    for number, cells in enumerate(reader, 2):
        if not any(c.strip() for c in cells):
            continue
        cell = dict(zip(header, (csv_value(c.strip()) for c in cells)))
        role = ROLE_WORDS.get(name_part(cell.get("rolle", "")))
        if role is None:
            raise AccountError(f"Zeile {number}: unbekannte Rolle „{cell.get('rolle', '')}“.")
        if not cell.get("vorname") and not cell.get("nachname"):
            raise AccountError(f"Zeile {number}: kein Name.")
        external = cell.get("id", "")
        if external:
            if external in seen:
                raise AccountError(f"Zeile {number}: die id „{external}“ steht zweimal in der Datei.")
            seen.add(external)
        groups = [g for g in re.split(r"[,\s]+", cell.get("gruppen", "")) if g]
        rows.append({"external_id": external[:100], "first_name": cell.get("vorname", "")[:100],
                     "last_name": cell.get("nachname", "")[:100], "role": role,
                     "class": cell.get("klasse", "")[:60], "groups": [g[:60] for g in groups],
                     "username": cell.get("benutzername", ""), "line": number})
    return rows


def check_rows(rows, groups=()):
    """Rows that did not come from parse_csv (the import from beste.schule,
    made by goldfish_bestschule in the app's root helper): the same limits,
    else AccountError. GROUPS: every group of the source as {"external_id",
    "name", "kind"}; a row names its groups by these ids ("group_ids").
    Returns (rows, groups)."""
    def text(value, limit):
        if not isinstance(value, str) or len(value) > limit or any(not c.isprintable() for c in value):
            raise AccountError("Ungültige Daten der Quelle.")
        return value.strip()
    if not isinstance(rows, list) or not isinstance(groups, list):
        raise AccountError("Ungültige Daten der Quelle.")
    kinds, known = [], set()
    for item in groups:
        if not isinstance(item, dict) or item.get("kind") not in ("class", "group"):
            raise AccountError("Ungültige Daten der Quelle.")
        external, name = text(item.get("external_id", ""), 100), text(item.get("name", ""), 60)
        if not external or not name or external in known:
            raise AccountError("Ungültige Daten der Quelle.")
        known.add(external)
        kinds.append({"external_id": external, "name": name, "kind": item["kind"]})
    clean, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or row.get("role") not in ROLES:
            raise AccountError("Ungültige Daten der Quelle.")
        external = text(row.get("external_id", ""), 100)
        if not external or external in seen:
            raise AccountError("Ungültige Daten der Quelle.")
        seen.add(external)
        refs = row.get("group_ids", [])
        if not isinstance(refs, list) or any(not isinstance(r, str) or r not in known for r in refs):
            raise AccountError("Ungültige Daten der Quelle.")
        first, last = text(row.get("first_name", ""), 100), text(row.get("last_name", ""), 100)
        if not first and not last:
            raise AccountError("Ungültige Daten der Quelle.")
        clean.append({"external_id": external, "first_name": first, "last_name": last, "role": row["role"],
                      "group_ids": list(dict.fromkeys(refs)), "class": "", "groups": [], "username": "", "line": 0})
    return clean, kinds


# --- The store ----------------------------------------------------------------------------

def empty_store():
    return {"version": 1, "pattern": "{vorname}.{nachname}", "school_write": "teachers",
            "next_uid": FIRST_UID, "next_gid": FIRST_GID, "accounts": [], "groups": []}


ID = re.compile(r"[A-Za-z0-9_-]{1,64}")                 # a deleted group's folder has it as its name
USERNAME = re.compile(r"[a-z0-9]([a-z0-9._-]{0,60}[a-z0-9])?")
SHARE = re.compile(r"[a-z0-9]([a-z0-9-]{0,60}[a-z0-9])?")


def check_store(data):
    """The accounts and groups of a backup, before a restore takes them over:
    AccountError unless every value is one this system could have written
    itself. The names become folders, shares and lines of Samba's
    configuration."""
    def need(ok, what):
        if not ok:
            raise AccountError(what)

    def text(value, limit, empty=True):
        return isinstance(value, str) and len(value) <= limit and (empty or value.strip()) \
            and not any(c in value for c in "\r\n\0")

    def moment(value):
        return value is None or value == "" or (text(value, 40) and parse_time(value) is not None)

    def number(value, first):
        return type(value) is int and first <= value < 2 ** 31

    need(isinstance(data, dict) and data.get("version") == 1, "unknown format")
    data = {**empty_store(), **data}
    accounts, groups, gone = data["accounts"], data["groups"], data.get("deleted_groups", [])
    for entries in (accounts, groups, gone):
        need(isinstance(entries, list) and all(isinstance(e, dict) for e in entries), "no list")
    check_pattern(data["pattern"])
    need(data["school_write"] in WRITE, "school folder")
    names, dirs, ids, numbers = set(RESERVED), set(), set(), set()

    def new(value, seen, what):
        need(value not in seen, f"{what} twice")
        seen.add(value)

    for place, group in enumerate(groups, 1):
        what = f"group {place}: "
        need(text(group.get("id"), 64) and ID.fullmatch(group["id"]), what + "id")
        new(group["id"], ids, what + "id")
        need(text(group.get("name"), 100, empty=False) and group["name"].isprintable(), what + "name")
        need(text(group.get("share"), 62) and SHARE.fullmatch(group["share"]), what + "share")
        new(group["share"], names, what + "share")
        folder = Store.dir_of(group)
        need(text(folder, 200) and folder.isprintable() and dir_name(folder, ()) == folder, what + "folder")
        new(folder.casefold(), dirs, what + "folder")
        need(number(group.get("gid"), FIRST_GID), what + "gid")
        new(group["gid"], numbers, what + "gid")
        need(group.get("kind") in ("class", "group") and group.get("write") in WRITE
             and isinstance(group.get("folder"), bool), what + "settings")
        need(text(group.get("external_id", ""), 100) and text(group.get("source", ""), 100), what + "source")
    need(number(data["next_gid"], max(numbers, default=FIRST_GID - 1) + 1), "next gid")
    numbers.clear()
    for place, account in enumerate(accounts, 1):
        what = f"account {place}: "
        need(text(account.get("id"), 64) and ID.fullmatch(account["id"]), what + "id")
        new(account["id"], ids, what + "id")
        need(text(account.get("username"), 62) and USERNAME.fullmatch(account["username"]), what + "username")
        new(account["username"], names, what + "username")
        need(number(account.get("uid"), FIRST_UID), what + "uid")
        new(account["uid"], numbers, what + "uid")
        need(account.get("role") in ROLES, what + "role")
        need(all(text(account.get(k, ""), 100) for k in ("first_name", "last_name", "external_id", "source",
                                                         "first_password")), what + "name")
        need(isinstance(account.get("groups", []), list) and all(text(g, 64) for g in account.get("groups", [])),
             what + "groups")
        need(text(account.get("password_hash", ""), 300)
             and re.fullmatch(r"(\$y\$[!-9;-~]+)?", account.get("password_hash", "")), what + "password")
        need(text(account.get("nt_hash", ""), 32)
             and re.fullmatch(r"([0-9A-F]{32})?", account.get("nt_hash", "")), what + "password")
        need(moment(account.get("deleted")) and moment(account.get("first_expires")), what + "time")
    need(number(data["next_uid"], max(numbers, default=FIRST_UID - 1) + 1), "next uid")
    for place, group in enumerate(gone, 1):
        need(text(group.get("id"), 64) and ID.fullmatch(group["id"]) and text(group.get("name", ""), 100)
             and moment(group.get("deleted")), f"deleted group {place}")


def write_private(path, text):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path + ".new", 0o600)
    os.replace(path + ".new", path)


def audit(text, path=None):
    """One line in the audit log (root only): who did what for whom. Never a
    password."""
    fd = os.open(path or AUDIT_LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(f"{now()} {text}\n")


class Store:
    """The accounts and groups. Not thread-safe by itself: goldfish-server
    holds its lock around every use."""

    def __init__(self, path=STORE, data_dir=DATA):
        self.path, self.data_dir = path, data_dir
        try:
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
            if not isinstance(self.data, dict) or self.data.get("version") != 1:
                raise ValueError("unknown format")
        except FileNotFoundError:
            self.data = empty_store()
        for key, value in empty_store().items():
            self.data.setdefault(key, value)

    def save(self):
        write_private(self.path, json.dumps(self.data, indent=1, ensure_ascii=False))

    # --- Lookups --------------------------------------------------------------------

    def accounts(self, deleted=False):
        return [a for a in self.data["accounts"] if bool(a.get("deleted")) == deleted]

    def account(self, account_id):
        for a in self.data["accounts"]:
            if a["id"] == account_id and not a.get("deleted"):
                return a
        raise AccountError("Das Konto gibt es nicht.")

    def by_username(self, username):
        username = (username or "").strip().lower()
        for a in self.data["accounts"]:
            if a["username"] == username and not a.get("deleted"):
                return a
        return None

    def group(self, group_id):
        for g in self.data["groups"]:
            if g["id"] == group_id:
                return g
        raise AccountError("Die Gruppe gibt es nicht.")

    def group_by_name(self, name):
        """Upper and lower case matter: Chor and chor are two groups."""
        name = name.strip()
        for g in self.data["groups"]:
            if g["name"] == name:
                return g
        return None

    def taken_names(self):
        """Usernames (also of deleted accounts whose files are kept) and share names."""
        return {a["username"] for a in self.data["accounts"]} | {g["share"] for g in self.data["groups"]}

    @staticmethod
    def dir_of(group):
        return group.get("dir") or group["share"]

    def taken_dirs(self, without=()):
        return {self.dir_of(g).casefold() for g in self.data["groups"] if g["id"] not in without}

    def move_dirs(self, moves):
        """Renames group folders [(old, new)] with what is inside; in two
        steps, so that one may take the name another one gives up."""
        base, steps = os.path.join(self.data_dir, "gruppen"), []
        for number, (old, new) in enumerate(moves):
            path, parked = os.path.join(base, old), os.path.join(base, f".umbenennen-{number}")
            if old != new and os.path.isdir(path) and not os.path.islink(path) and not os.path.lexists(parked):
                os.rename(path, parked)
                steps.append((parked, os.path.join(base, new)))
        for parked, path in steps:
            if not os.path.lexists(path):
                os.rename(parked, path)

    @staticmethod
    def display_name(account):
        return " ".join(p for p in (account.get("first_name", ""), account.get("last_name", "")) if p) \
            or account["username"]

    def class_of(self, account):
        """The class, otherwise the first group (the password list's column)."""
        groups = [self.group(g) for g in account.get("groups", []) if any(x["id"] == g for x in self.data["groups"])]
        classes = [g for g in groups if g["kind"] == "class"]
        chosen = classes[0] if classes else (groups[0] if groups else None)
        return chosen["name"] if chosen else ""

    def public(self, account):
        """An account as the app sees it: no hash; the first password only
        as "has one" (the password list asks for them separately)."""
        groups = [g for g in self.data["groups"] if g["id"] in account.get("groups", [])]
        return {"id": account["id"], "external_id": account.get("external_id", ""),
                "source": account.get("source", ""), "username": account["username"],
                "first_name": account.get("first_name", ""), "last_name": account.get("last_name", ""),
                "display_name": self.display_name(account), "role": account["role"],
                "groups": [g["name"] for g in groups], "group_ids": [g["id"] for g in groups],
                "class": self.class_of(account),
                "password": "first" if account.get("first_password") else ("own" if account.get("nt_hash") else "none"),
                "first_expires": account.get("first_expires") or "", "locked": bool(account.get("locked"))}

    def public_group(self, group):
        members = [a for a in self.accounts() if group["id"] in a.get("groups", [])]
        return {"id": group["id"], "external_id": group.get("external_id", ""), "source": group.get("source", ""),
                "name": group["name"], "kind": group["kind"], "share": group["share"],
                "dir": self.dir_of(group), "folder": group["folder"], "write": group["write"],
                "pupils": sum(1 for a in members if a["role"] == "pupil"),
                "teachers": [self.display_name(a) for a in members if a["role"] != "pupil"],
                "members": len(members)}

    # --- Changes --------------------------------------------------------------------

    def new_group(self, name, kind="group", source="manual", external_id="", folder=True, unique=True,
                  folder_name=None):
        """A group's identity is its id; names need not be unique, but a group
        made by hand may not take the exact name of another one (UNIQUE). Its
        folder ("dir") is unique ignoring case (dir_name)."""
        name = (name or "").strip()
        if not name or len(name) > 60 or any(not c.isprintable() for c in name):
            raise AccountError("Der Gruppenname ist leer oder zu lang.")
        if unique and self.group_by_name(name):
            raise AccountError(f"Die Gruppe „{name}“ gibt es schon.")
        group = {"id": secrets.token_hex(8), "external_id": external_id, "source": source, "name": name,
                 "kind": kind if kind in ("class", "group") else "group",
                 "share": share_name(name, self.taken_names()),
                 "dir": folder_name or dir_name(name, self.taken_dirs()),
                 "folder": bool(folder),
                 "write": "all", "gid": self.data["next_gid"]}
        self.data["next_gid"] += 1
        self.data["groups"].append(group)
        return group

    def ensure_group(self, name, kind, source):
        group = self.group_by_name(name)
        if group is None:
            group = self.new_group(name, kind, source)
        elif kind == "class" and group["kind"] != "class":
            group["kind"] = "class"
        return group

    def new_account(self, first, last, role, groups=(), source="manual", external_id="", username=None):
        if role not in ROLES:
            raise AccountError("Unbekannte Rolle.")
        first, last = (first or "").strip()[:100], (last or "").strip()[:100]
        if not first and not last:
            raise AccountError("Vorname oder Nachname fehlt.")
        name = username or build_username(self.data["pattern"], first, last, self.taken_names())
        account = {"id": secrets.token_hex(8), "external_id": external_id, "source": source, "username": name,
                   "first_name": first, "last_name": last, "role": role, "groups": list(groups),
                   "uid": self.data["next_uid"], "password_hash": "", "nt_hash": "",
                   "first_password": first_password(), "first_expires": None,
                   "created": now(), "deleted": None}
        self.data["next_uid"] += 1
        self.data["accounts"].append(account)
        return account

    def reset_password(self, account):
        """A new first password, valid for one sign-in until midnight; the
        account leaves Samba until its owner sets an own password."""
        account["first_password"] = first_password()
        account["first_expires"] = next_midnight()
        account["password_hash"] = ""
        account["nt_hash"] = ""
        return account["first_password"]

    def set_password(self, account, password):
        check_new_password(password)
        account["password_hash"] = hash_password(password)
        account["nt_hash"] = nt_hash(password)
        account["first_password"] = ""
        account["first_expires"] = None

    def delete_account(self, account):
        account["deleted"] = now()
        account["password_hash"] = account["nt_hash"] = account["first_password"] = ""

    def delete_group(self, group):
        for account in self.data["accounts"]:
            if group["id"] in account.get("groups", []):
                account["groups"].remove(group["id"])
        self.data["groups"].remove(group)
        # The folder leaves the shares at once and frees its name; it is kept
        # as long as a deleted account's files (purge).
        path = os.path.join(self.data_dir, "gruppen", self.dir_of(group))
        kept = os.path.join(self.data_dir, TRASH, group["id"])
        if os.path.isdir(path) and not os.path.islink(path) and not os.path.lexists(kept):
            os.makedirs(os.path.dirname(kept), mode=0o700, exist_ok=True)
            os.rename(path, kept)
        self.data.setdefault("deleted_groups", []).append({"id": group["id"], "name": group["name"],
                                                           "deleted": now()})

    def purge(self, days=KEEP_DELETED_DAYS):
        """Deleted accounts and deleted groups older than DAYS: their folder
        and their entry go. Returns the usernames removed."""
        limit = datetime.now(timezone.utc) - timedelta(days=days)
        gone = []
        for group in list(self.data.get("deleted_groups", [])):
            moment = parse_time(group.get("deleted") or "")
            if moment and moment < limit:
                folder = os.path.join(self.data_dir, TRASH, group["id"])
                if os.path.isdir(folder) and not os.path.islink(folder):
                    shutil.rmtree(folder, ignore_errors=True)
                self.data["deleted_groups"].remove(group)
        for account in list(self.data["accounts"]):
            moment = parse_time(account.get("deleted") or "")
            if moment and moment < limit:
                folder = os.path.join(self.data_dir, "eigene", account["username"])
                if os.path.isdir(folder) and not os.path.islink(folder):
                    shutil.rmtree(folder, ignore_errors=True)
                self.data["accounts"].remove(account)
                gone.append(account["username"])
        return gone

    # --- Sign-in --------------------------------------------------------------------

    def check_sign_in(self, account, password):
        """"own", "first" or None (wrong, a first password that expired, or
        a locked account)."""
        if account.get("locked"):
            return None
        if account.get("first_password"):
            expires = parse_time(account.get("first_expires") or "")
            if expires and expires <= datetime.now(timezone.utc):
                return None
            import hmac
            if isinstance(password, str) and hmac.compare_digest(password.encode(), account["first_password"].encode()):
                return "first"
            return None
        return "own" if password_matches(password, account.get("password_hash")) else None

    # --- Import -----------------------------------------------------------------------

    def plan_groups(self, source, source_groups, delete_groups=(), old_word="alt"):
        """How the groups of a source that has ids (beste.schule) meet the
        groups here: {"match": {external id: group}, "new": [source groups
        with "dir"], "changed": [...], "missing": [...]}. A group is the group
        with the same external id of that source, whatever its name. Only a
        group without an external id (made by hand or by a CSV file) is taken
        by its exact name, and the import then gives it the id.

        A group of the source that is no longer there and whose name a group
        of the source now has is "replaced" (beste.schule: last year's 5a
        beside the new 5a; the app proposes to delete it). Deleted
        (DELETE_GROUPS), it gives up its folder name; kept, it is renamed
        "<name> OLD_WORD" ("5a alt": "kept_name", "kept_dir"; a number from 2
        on if that name is taken), so that the current groups have the plain
        names. Then the renamed and the new groups get their folder names
        (folder_order)."""
        own = {g["external_id"]: g for g in self.data["groups"]
               if g.get("external_id") and g.get("source") == source}
        order = sorted(source_groups, key=external_order)
        match, new, changed, renamed, taken = {}, [], [], [], set()
        for item in order:
            group = own.get(item["external_id"])
            if group is None:
                group = next((g for g in self.data["groups"] if not g.get("external_id")
                              and g["name"] == item["name"] and g["id"] not in taken), None)
            if group is None:
                new.append(dict(item))
                continue
            taken.add(group["id"])
            match[item["external_id"]] = group
            entry = {"id": group["id"], "name": item["name"], "kind": item["kind"], "changes": []}
            if group["name"] != item["name"]:
                entry["changes"].append(f"Name {group['name']} → {item['name']}")
                renamed.append((entry, group))
            if group["kind"] != item["kind"]:
                entry["changes"].append(f"{KIND_NAMES[group['kind']]} → {KIND_NAMES[item['kind']]}")
            if entry["changes"]:
                changed.append(entry)
        incoming = {item["name"] for item in order}
        names = {g["name"] for g in self.data["groups"]} | incoming
        missing, moved = [], {group["id"] for _entry, group in renamed}
        for group in own.values():
            if group["id"] in taken:
                continue
            entry = {"id": group["id"], "name": group["name"], "kind": group["kind"], "dir": self.dir_of(group)}
            if group["id"] in delete_groups:
                entry["delete"] = True
                moved.add(group["id"])
            if group["name"] in incoming:
                entry["replaced"] = True
                if not entry.get("delete"):
                    kept, number = f"{group['name']} {old_word}", 2
                    while kept in names:
                        kept, number = f"{group['name']} {old_word} {number}", number + 1
                    names.add(kept)
                    entry["kept_name"] = kept
                    moved.add(group["id"])
            missing.append(entry)
        dirs = self.taken_dirs(without=moved)
        for entry in missing:
            if "kept_name" in entry:
                entry["kept_dir"] = dir_name(entry["kept_name"], dirs)
                dirs.add(entry["kept_dir"].casefold())
        for entry, group in sorted(renamed, key=lambda pair: folder_order(dict(pair[0], external_id=pair[1]["external_id"]))):
            entry["dir"] = dir_name(entry["name"], dirs)
            dirs.add(entry["dir"].casefold())
            if entry["dir"] != entry["name"]:
                entry["changes"].append(f"Ordner {entry['dir']}")
        for item in sorted(new, key=folder_order):
            item["dir"] = dir_name(item["name"], dirs)
            dirs.add(item["dir"].casefold())
        return {"match": match, "new": new, "changed": changed, "missing": missing}

    def preview(self, rows, source="csv", source_groups=None, delete_groups=(), old_word="alt"):
        """What an import would change: {"new": [...], "changed": [...],
        "missing": [...], "unchanged": n, "new_groups": [names],
        "changed_groups": [...], "missing_groups": [...], "folders": [new groups
        whose folder name differs from their name]}. Accounts are matched
        by id (external_id of the same source) if the source has one, otherwise
        by username. SOURCE_GROUPS (beste.schule): every group of the source as
        {"external_id", "name", "kind"}; the rows then name their groups by
        these ids ("group_ids") and groups are matched by id (plan_groups).
        Without it (CSV) groups are matched by their exact name."""
        new, changed, matched = [], [], set()
        by_id = source_groups is not None
        plan = self.plan_groups(source, source_groups, delete_groups, old_word) if by_id else None
        info = {g["external_id"]: g for g in source_groups} if by_id else {}
        accounts = self.accounts()
        taken = self.taken_names()
        for row in rows:
            account = None
            if row["external_id"]:
                account = next((a for a in accounts if a.get("external_id") == row["external_id"]
                                and a.get("source") == source), None)
            if account is None and row.get("username"):
                account = next((a for a in accounts if a["username"] == row["username"].strip().lower()), None)
            if by_id:
                refs = sorted(dict.fromkeys(e for e in row.get("group_ids", []) if e in info),
                              key=lambda e: info[e]["kind"] != "class")
                groups = [info[e]["name"] for e in refs]
                target = {plan["match"][e]["id"] if e in plan["match"] else ("new", e) for e in refs}
            else:
                refs = None
                groups = ([row["class"]] if row["class"] else []) + [g for g in row["groups"] if g != row["class"]]
                found = {name: self.group_by_name(name) for name in groups}
                target = {found[name]["id"] if found[name] else ("new", name) for name in groups}
            if account is None:
                name = build_username(self.data["pattern"], row["first_name"], row["last_name"], taken)
                taken.add(name)
                new.append({"row": row, "username": name, "display_name": f"{row['first_name']} {row['last_name']}".strip(),
                            "role": row["role"], "groups": groups, "refs": refs})
                continue
            matched.add(account["id"])
            current = self.public(account)
            changes = []
            if (row["first_name"], row["last_name"]) != (account["first_name"], account["last_name"]):
                changes.append(f"Name {current['display_name']} → {row['first_name']} {row['last_name']}".strip())
            if row["role"] != account["role"]:
                changes.append(f"Rolle {ROLE_NAMES[account['role']]} → {ROLE_NAMES[row['role']]}")
            if target != set(account.get("groups", [])):
                if sorted(groups) == sorted(current["groups"]):
                    # The same names, other groups (beste.schule: a new school year).
                    changes.append("Gruppen neu zugeordnet")
                else:
                    changes.append(f"Gruppen {', '.join(current['groups']) or '–'} → {', '.join(groups) or '–'}")
            if changes:
                changed.append({"row": row, "id": account["id"], "username": account["username"],
                                "display_name": f"{row['first_name']} {row['last_name']}".strip(),
                                "role": row["role"], "groups": groups, "refs": refs, "changes": changes})
        missing = [{"id": a["id"], "username": a["username"], "display_name": self.display_name(a),
                    "role": a["role"], "groups": self.public(a)["groups"]}
                   for a in accounts if a.get("source") == source and a["id"] not in matched]
        unchanged = len(matched) - len(changed)
        if by_id:
            new_groups = [g["name"] for g in plan["new"]]
            changed_groups, missing_groups = plan["changed"], plan["missing"]
            folders = [{"name": g["name"], "dir": g["dir"]} for g in plan["new"] if g["dir"] != g["name"]]
        else:
            names, dirs = {g["name"] for g in self.data["groups"]}, self.taken_dirs()
            new_groups, changed_groups, missing_groups, folders = [], [], [], []
            for name in [g for item in new + changed for g in item["groups"]]:
                if name not in names:
                    names.add(name)
                    new_groups.append(name)
                    folder = dir_name(name, dirs)
                    dirs.add(folder.casefold())
                    if folder != name:
                        folders.append({"name": name, "dir": folder})
        return {"new": new, "changed": changed, "missing": missing, "unchanged": unchanged,
                "matched": sorted(matched), "new_groups": new_groups, "changed_groups": changed_groups,
                "missing_groups": missing_groups, "folders": folders}

    def apply_import(self, rows, missing="keep", source="csv", source_groups=None, delete_groups=(), old_word="alt"):
        """Applies what preview() shows; accounts no longer in the source are
        kept, locked or deleted (MISSING: "keep", "lock", "delete"); an
        account of the source is unlocked. A group no longer in the source is
        kept unless its id is in DELETE_GROUPS: then it is deleted like a
        group deleted by hand. A group whose name changed in the source keeps
        its share and folder. Returns the preview with the deleted and the
        locked usernames and the names of the deleted groups."""
        if missing not in MISSING:
            raise AccountError("Unbekannte Einstellung.")
        result = self.preview(rows, source, source_groups, delete_groups, old_word)
        store_ids, deleted_groups = {}, []
        if source_groups is not None:
            # First the groups that are gone give up their names, then the
            # renamed ones move, then the new ones are made.
            plan = self.plan_groups(source, source_groups, delete_groups, old_word)
            moves = []
            for entry in plan["missing"]:
                group = self.group(entry["id"])
                if entry.get("delete"):
                    self.delete_group(group)
                    deleted_groups.append(entry["name"])
                elif "kept_name" in entry:
                    moves.append((self.dir_of(group), entry["kept_dir"]))
                    group.update(name=entry["kept_name"], dir=entry["kept_dir"])
            for entry in plan["changed"]:
                if "dir" in entry:
                    group = self.group(entry["id"])
                    moves.append((self.dir_of(group), entry["dir"]))
                    group["dir"] = entry["dir"]
            self.move_dirs(moves)
            fresh = {item["external_id"]: item for item in plan["new"]}
            for item in sorted(source_groups, key=external_order):
                group = plan["match"].get(item["external_id"])
                if group is None:
                    group = self.new_group(item["name"], item["kind"], source, item["external_id"], unique=False,
                                           folder_name=fresh[item["external_id"]]["dir"])
                else:
                    group.update(name=item["name"], kind=item["kind"], external_id=item["external_id"], source=source)
                store_ids[item["external_id"]] = group["id"]
        for account_id in result["matched"]:
            self.account(account_id)["locked"] = False

        def group_ids(item):
            row = item["row"]
            if item["refs"] is not None:
                return [store_ids[e] for e in item["refs"]]
            classes = {row["class"], *row.get("classes", ())}
            return [self.ensure_group(name, "class" if name in classes else "group", source)["id"]
                    for name in item["groups"]]
        for item in result["new"]:
            row = item["row"]
            self.new_account(row["first_name"], row["last_name"], row["role"],
                             group_ids(item), source, row["external_id"], username=item["username"])
        for item in result["changed"]:
            row, account = item["row"], self.account(item["id"])
            account.update(first_name=row["first_name"], last_name=row["last_name"], role=row["role"],
                           groups=group_ids(item))
            if row["external_id"]:
                account.update(external_id=row["external_id"], source=source)
        deleted, locked = [], []
        for item in result["missing"]:
            if missing == "delete":
                self.delete_account(self.account(item["id"]))
                deleted.append(item["username"])
            elif missing == "lock":
                self.account(item["id"])["locked"] = True
                locked.append(item["username"])
        result["deleted"], result["locked"], result["deleted_groups"] = deleted, locked, deleted_groups
        return result

    def export_csv(self, separator=";"):
        out = io.StringIO()
        writer = csv.writer(out, delimiter=separator, lineterminator="\r\n")
        writer.writerow(CSV_COLUMNS)
        role_word = {"pupil": "Schüler:in", "teacher": "Lehrer:in", "admin": "Admin"}
        for account in sorted(self.accounts(), key=lambda a: (a["last_name"].lower(), a["first_name"].lower())):
            info = self.public(account)
            cls = next((g["name"] for g in self.data["groups"] if g["id"] in account["groups"] and g["kind"] == "class"), "")
            others = [g for g in info["groups"] if g != cls]
            writer.writerow(map(csv_cell, (account.get("external_id", ""), account["first_name"], account["last_name"],
                                           role_word[account["role"]], cls, " ".join(others), account["username"])))
        return out.getvalue()

    def password_list(self, group_id=None):
        """The accounts with a first password (one group, or the whole school):
        group (the class, otherwise the first group), display name, username,
        first password; sorted by group and name."""
        rows = []
        for account in self.accounts():
            if not account.get("first_password"):
                continue
            if group_id and group_id not in account.get("groups", []):
                continue
            rows.append({"group": self.class_of(account), "display_name": self.display_name(account),
                         "username": account["username"], "password": account["first_password"],
                         "last_name": account["last_name"].lower(), "first_name": account["first_name"].lower()})
        rows.sort(key=lambda r: (r["group"].lower(), r["last_name"], r["first_name"], r["username"]))
        for row in rows:
            del row["last_name"], row["first_name"]
        return rows

    # --- Samba and folders --------------------------------------------------------------

    def drives(self, account):
        """The shares of an account: own folder, its groups' folders, school."""
        result = [{"name": "Persönlicher Ordner", "share": account["username"]}]
        for group in self.data["groups"]:
            if group["folder"] and group["id"] in account.get("groups", []):
                result.append({"name": self.dir_of(group), "share": group["share"]})
        result.append({"name": "Schule", "share": SCHOOL_SHARE})
        return result

    def samba_users(self):
        """The accounts Samba knows: not deleted and with an own password."""
        return [a for a in self.accounts() if a.get("nt_hash") and not a.get("locked")]

    def samba_config(self, read_only=False):
        """The sambacc configuration (samba-container-config v0). Users and
        groups come only from here; permissions method "none" (the container
        never walks or changes the folders)."""
        users = self.samba_users()
        names = {a["id"]: a["username"] for a in users}
        none = {"method": "none"}
        writable = "yes" if read_only else "no"

        def share(path, valid, group, write):
            options = {"path": path, "valid users": valid, "force group": group,
                       "create mask": "0660", "directory mask": "2770", "browseable": "yes"}
            if read_only:
                options["read only"] = "yes"
            elif write == "all":
                options["read only"] = "no"
            else:
                options["read only"] = "yes"
                options["write list"] = "@gf-lehrer"
            return {"options": options, "permissions": none}

        shares = {"homes": {"options": {"path": "/data/eigene/%S", "valid users": "%S", "browseable": "no",
                                        "read only": writable, "create mask": "0600", "directory mask": "0700"},
                            "permissions": none},
                  SCHOOL_SHARE: share(f"/data/{SCHOOL_SHARE}", "@gf-alle", "gf-alle", self.data["school_write"])}
        groups = [{"name": "gf-alle", "gid": GID_ALL, "members": sorted(names.values())},
                  {"name": "gf-lehrer", "gid": GID_TEACHERS,
                   "members": sorted(a["username"] for a in users if a["role"] != "pupil")}]
        for group in self.data["groups"]:
            members = sorted(names[i] for i in names if group["id"] in self.account(i).get("groups", []))
            groups.append({"name": f"gf-{group['share']}", "gid": group["gid"], "members": members})
            if group["folder"]:
                shares[group["share"]] = share(f"/data/gruppen/{self.dir_of(group)}", f"@gf-{group['share']}",
                                               f"gf-{group['share']}", group["write"])
        # Groups without members are left out of "members" (sambacc wants a list).
        return {
            "samba-container-config": "v0",
            "configs": {"goldfish": {"instance_name": "SCHULSERVER", "shares": sorted(shares),
                                     "globals": ["goldfish"], "permissions": none}},
            "globals": {"goldfish": {"options": {
                "security": "user",
                # Only SMB 3.1.1, encrypted and signed: nobody in the network reads files along.
                "server min protocol": "SMB3_11", "server smb encrypt": "required", "server signing": "mandatory",
                "load printers": "no", "printing": "bsd",
                "printcap name": "/dev/null", "disable spoolss": "yes", "map to guest": "Never",
                "unix password sync": "no", "guest ok": "no", "server string": "Schulserver",
                # No names of accounts, groups or shares without signing in.
                "restrict anonymous": "2"}}},
            "shares": shares,
            "users": {"all_entries": [{"name": a["username"], "uid": a["uid"], "gid": GID_ALL,
                                       "nt_hash": a["nt_hash"]} for a in users]},
            "groups": {"all_entries": groups},
        }

    def ensure_folders(self):
        """Every folder exists with its owner and mode (not what is inside)."""
        base = self.data_dir
        os.makedirs(base, mode=0o755, exist_ok=True)
        for sub in ("eigene", "gruppen"):
            os.makedirs(os.path.join(base, sub), mode=0o755, exist_ok=True)
            os.chmod(os.path.join(base, sub), 0o755)

        def folder(path, uid, gid, mode):
            if not os.path.isdir(path):
                os.makedirs(path, exist_ok=True)
            info = os.lstat(path)
            if (info.st_uid, info.st_gid) != (uid, gid):
                os.lchown(path, uid, gid)
            if stat.S_IMODE(info.st_mode) != mode:
                os.chmod(path, mode)
        folder(os.path.join(base, SCHOOL_SHARE), 0, GID_ALL, 0o2770)
        for account in self.accounts():
            folder(os.path.join(base, "eigene", account["username"]), account["uid"], GID_ALL, 0o700)
        for group in self.data["groups"]:
            if group["folder"]:
                folder(os.path.join(base, "gruppen", self.dir_of(group)), 0, group["gid"], 0o2770)

    def fix_folders(self):
        """"Mit Ordnern abgleichen": owners and modes of everything in the
        folders, after files were copied in directly. Own folders: the
        account's, 0600/0700; group and school folders: the group's,
        group-writable, directories with the setgid bit."""
        self.ensure_folders()
        known = {a["uid"] for a in self.data["accounts"]}

        def walk(top, uid, gid, file_mode, dir_mode):
            for root, dirs, files in os.walk(top):
                for name in dirs + files:
                    path = os.path.join(root, name)
                    try:
                        info = os.lstat(path)
                    except OSError:
                        continue
                    if stat.S_ISLNK(info.st_mode):
                        continue
                    owner = uid if uid is not None else (info.st_uid if info.st_uid in known else 0)
                    if (info.st_uid, info.st_gid) != (owner, gid):
                        os.lchown(path, owner, gid)
                    mode = dir_mode if stat.S_ISDIR(info.st_mode) else file_mode
                    if stat.S_IMODE(info.st_mode) != mode:
                        os.chmod(path, mode)
        for account in self.accounts():
            walk(os.path.join(self.data_dir, "eigene", account["username"]), account["uid"], GID_ALL, 0o600, 0o700)
        for group in self.data["groups"]:
            if group["folder"]:
                walk(os.path.join(self.data_dir, "gruppen", self.dir_of(group)), None, group["gid"], 0o660, 0o2770)
        walk(os.path.join(self.data_dir, SCHOOL_SHARE), None, GID_ALL, 0o660, 0o2770)

    def scan(self):
        """How much each own folder, group folder and the school folder use,
        with the largest file and the account that wrote it (its owner; Samba
        writes as the signed-in account): [{"kind", "id", "name", "bytes",
        "largest", "largest_bytes", "largest_by"}], sorted by size."""
        names = {a["uid"]: a["username"] for a in self.data["accounts"]}
        owner = {}

        def measure(top):
            total, largest, largest_bytes = 0, "", 0
            for root, dirs, files in os.walk(top):
                for name in files:
                    try:
                        info = os.lstat(os.path.join(root, name))
                    except OSError:
                        continue
                    used = info.st_blocks * 512
                    total += used
                    if used > largest_bytes:
                        largest, largest_bytes = os.path.relpath(os.path.join(root, name), top), used
                        owner[top] = names.get(info.st_uid, "")
            return total, largest, largest_bytes
        items = []
        for account in self.accounts():
            total, largest, size = measure(os.path.join(self.data_dir, "eigene", account["username"]))
            items.append({"kind": "account", "id": account["id"], "name": self.display_name(account),
                          "username": account["username"], "role": account["role"],
                          "class": self.class_of(account), "bytes": total, "largest": largest, "largest_bytes": size,
                          "largest_by": owner.get(os.path.join(self.data_dir, "eigene", account["username"]), "")})
        for group in self.data["groups"]:
            if group["folder"]:
                total, largest, size = measure(os.path.join(self.data_dir, "gruppen", self.dir_of(group)))
                items.append({"kind": "group", "id": group["id"], "name": group["name"], "bytes": total,
                              "largest": largest, "largest_bytes": size,
                              "largest_by": owner.get(os.path.join(self.data_dir, "gruppen", self.dir_of(group)), "")})
        total, largest, size = measure(os.path.join(self.data_dir, SCHOOL_SHARE))
        items.append({"kind": "school", "id": SCHOOL_SHARE, "name": "Schule", "bytes": total,
                      "largest": largest, "largest_bytes": size,
                      "largest_by": owner.get(os.path.join(self.data_dir, SCHOOL_SHARE), "")})
        items.sort(key=lambda i: (-i["bytes"], i["name"].lower()))
        return items


def disk(path=DATA):
    """(total, free) bytes of the file system of PATH."""
    info = os.statvfs(path if os.path.exists(path) else os.path.dirname(path))
    return info.f_blocks * info.f_frsize, info.f_bavail * info.f_frsize
