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
EXACT_SOURCES = ("beste.schule",)               # sources whose group names differ by case only
MISSING = ("keep", "lock", "delete")             # accounts no longer in an import's source
FIRST_UID, FIRST_GID = 200000, 300100
GID_ALL, GID_TEACHERS = 300000, 300001          # Samba groups gf-alle and gf-lehrer
MIN_PASSWORD = 8
KEEP_DELETED_DAYS = 30
FREE_LIMIT = 5 * 1024 ** 3                      # below this, all shares are read-only
SCHOOL_SHARE = "schule"
# Names the username of an account and the share of a group may not take.
RESERVED = {SCHOOL_SHARE, "homes", "global", "printers", "ipc$", "admin", "root", "schule"}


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
        cell = dict(zip(header, (c.strip() for c in cells)))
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
    made by goldfish_bestschule in the app's root helper): the same shape
    and limits, else AccountError. Returns (rows, groups)."""
    def text(value, limit):
        if not isinstance(value, str) or len(value) > limit or any(not c.isprintable() for c in value):
            raise AccountError("Ungültige Daten der Quelle.")
        return value.strip()
    if not isinstance(rows, list) or not isinstance(groups, list):
        raise AccountError("Ungültige Daten der Quelle.")
    clean, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or row.get("role") not in ROLES:
            raise AccountError("Ungültige Daten der Quelle.")
        external = text(row.get("external_id", ""), 100)
        if not external or external in seen:
            raise AccountError("Ungültige Daten der Quelle.")
        seen.add(external)
        names = row.get("groups", [])
        classes = row.get("classes", [])
        if not isinstance(names, list) or not isinstance(classes, list):
            raise AccountError("Ungültige Daten der Quelle.")
        first, last = text(row.get("first_name", ""), 100), text(row.get("last_name", ""), 100)
        if not first and not last:
            raise AccountError("Ungültige Daten der Quelle.")
        clean.append({"external_id": external, "first_name": first, "last_name": last, "role": row["role"],
                      "class": text(row.get("class", ""), 60), "groups": [text(g, 60) for g in names if g],
                      "classes": [text(c, 60) for c in classes if c], "username": "", "line": 0})
    kinds = []
    for item in groups:
        if not isinstance(item, (list, tuple)) or len(item) != 2 or item[1] not in ("class", "group"):
            raise AccountError("Ungültige Daten der Quelle.")
        name = text(item[0], 60)
        if name:
            kinds.append((name, item[1]))
    return clean, kinds


# --- The store ----------------------------------------------------------------------------

def empty_store():
    return {"version": 1, "pattern": "{vorname}.{nachname}", "school_write": "teachers",
            "next_uid": FIRST_UID, "next_gid": FIRST_GID, "accounts": [], "groups": []}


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

    def group_by_name(self, name, exact=False):
        """Group names are matched ignoring case (a CSV file or a person may
        write 7A for 7a), but exactly for a source whose names differ by case
        only (EXACT_SOURCES: beste.schule has 11bio1 and 11BIO1 as two
        courses)."""
        name = name.strip()
        for g in self.data["groups"]:
            if g["name"] == name or (not exact and g["name"].lower() == name.lower()):
                return g
        return None

    def taken_names(self):
        """Usernames (also of deleted accounts whose files are kept) and share names."""
        return {a["username"] for a in self.data["accounts"]} | {g["share"] for g in self.data["groups"]}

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
                "folder": group["folder"], "write": group["write"],
                "pupils": sum(1 for a in members if a["role"] == "pupil"),
                "teachers": [self.display_name(a) for a in members if a["role"] != "pupil"],
                "members": len(members)}

    # --- Changes --------------------------------------------------------------------

    def new_group(self, name, kind="group", source="manual", external_id="", folder=True):
        exact = source in EXACT_SOURCES
        name = (name or "").strip()
        if not name or len(name) > 60 or any(not c.isprintable() for c in name):
            raise AccountError("Der Gruppenname ist leer oder zu lang.")
        if self.group_by_name(name, exact):
            raise AccountError(f"Die Gruppe „{name}“ gibt es schon.")
        group = {"id": secrets.token_hex(8), "external_id": external_id, "source": source, "name": name,
                 "kind": kind if kind in ("class", "group") else "group",
                 "share": share_name(name, self.taken_names()), "folder": bool(folder),
                 "write": "all", "gid": self.data["next_gid"]}
        self.data["next_gid"] += 1
        self.data["groups"].append(group)
        return group

    def ensure_group(self, name, kind, source):
        group = self.group_by_name(name, source in EXACT_SOURCES)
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

    def purge(self, days=KEEP_DELETED_DAYS):
        """Deleted accounts older than DAYS: their folder and their entry go.
        Returns the usernames removed."""
        limit = datetime.now(timezone.utc) - timedelta(days=days)
        gone = []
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

    def preview(self, rows, source="csv", source_groups=()):
        """What an import would change: {"new": [...], "changed": [...],
        "missing": [...], "unchanged": n, "new_groups": [names]}. Matched by
        id (external_id of the same source) if the file has one, otherwise by
        username. SOURCE_GROUPS: further (name, kind) the source has (beste.schule:
        every group, also one without members); groups are matched by name."""
        new, changed, matched = [], [], set()
        fold = (lambda n: n) if source in EXACT_SOURCES else str.lower
        accounts = self.accounts()
        taken = self.taken_names()
        for row in rows:
            account = None
            if row["external_id"]:
                account = next((a for a in accounts if a.get("external_id") == row["external_id"]
                                and a.get("source") == source), None)
            if account is None and row.get("username"):
                account = next((a for a in accounts if a["username"] == row["username"].strip().lower()), None)
            groups = ([row["class"]] if row["class"] else []) + [g for g in row["groups"] if g != row["class"]]
            if account is None:
                name = build_username(self.data["pattern"], row["first_name"], row["last_name"], taken)
                taken.add(name)
                new.append({"row": row, "username": name, "display_name": f"{row['first_name']} {row['last_name']}".strip(),
                            "role": row["role"], "groups": groups})
                continue
            matched.add(account["id"])
            current = self.public(account)
            changes = []
            if (row["first_name"], row["last_name"]) != (account["first_name"], account["last_name"]):
                changes.append(f"Name {current['display_name']} → {row['first_name']} {row['last_name']}".strip())
            if row["role"] != account["role"]:
                changes.append(f"Rolle {ROLE_NAMES[account['role']]} → {ROLE_NAMES[row['role']]}")
            if sorted(map(fold, groups)) != sorted(map(fold, current["groups"])):
                changes.append(f"Gruppen {', '.join(current['groups']) or '–'} → {', '.join(groups) or '–'}")
            if changes:
                changed.append({"row": row, "id": account["id"], "username": account["username"],
                                "display_name": f"{row['first_name']} {row['last_name']}".strip(),
                                "role": row["role"], "groups": groups, "changes": changes})
        missing = [{"id": a["id"], "username": a["username"], "display_name": self.display_name(a),
                    "role": a["role"], "groups": self.public(a)["groups"]}
                   for a in accounts if a.get("source") == source and a["id"] not in matched]
        unchanged = len(matched) - len(changed)
        names = {fold(g["name"]) for g in self.data["groups"]}
        new_groups = []
        for name in [n for n, _k in source_groups] + [g for item in new + changed for g in item["groups"]]:
            if fold(name) not in names:
                names.add(fold(name))
                new_groups.append(name)
        return {"new": new, "changed": changed, "missing": missing, "unchanged": unchanged,
                "matched": sorted(matched), "new_groups": new_groups}

    def apply_import(self, rows, missing="keep", source="csv", source_groups=()):
        """Applies what preview() shows; accounts no longer in the source are
        kept, locked or deleted (MISSING: "keep", "lock", "delete"); an
        account of the source is unlocked. Returns the preview with the
        deleted and the locked usernames."""
        if missing not in MISSING:
            raise AccountError("Unbekannte Einstellung.")
        result = self.preview(rows, source, source_groups)
        for name, kind in source_groups:
            self.ensure_group(name, kind, source)
        for account_id in result["matched"]:
            self.account(account_id)["locked"] = False

        def group_ids(names, row):
            classes = {row["class"], *row.get("classes", ())}
            return [self.ensure_group(name, "class" if name in classes else "group", source)["id"]
                    for name in names]
        for item in result["new"]:
            row = item["row"]
            self.new_account(row["first_name"], row["last_name"], row["role"],
                             group_ids(item["groups"], row), source, row["external_id"],
                             username=item["username"])
        for item in result["changed"]:
            row, account = item["row"], self.account(item["id"])
            account.update(first_name=row["first_name"], last_name=row["last_name"], role=row["role"],
                           groups=group_ids(item["groups"], row))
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
        result["deleted"], result["locked"] = deleted, locked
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
            writer.writerow([account.get("external_id", ""), account["first_name"], account["last_name"],
                             role_word[account["role"]], cls, " ".join(others), account["username"]])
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
        result = [{"name": "Eigene", "share": account["username"]}]
        for group in self.data["groups"]:
            if group["folder"] and group["id"] in account.get("groups", []):
                result.append({"name": group["name"], "share": group["share"]})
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
                shares[group["share"]] = share(f"/data/gruppen/{group['share']}", f"@gf-{group['share']}",
                                               f"gf-{group['share']}", group["write"])
        # Groups without members are left out of "members" (sambacc wants a list).
        return {
            "samba-container-config": "v0",
            "configs": {"goldfish": {"instance_name": "SCHULSERVER", "shares": sorted(shares),
                                     "globals": ["goldfish"], "permissions": none}},
            "globals": {"goldfish": {"options": {
                "security": "user", "server min protocol": "SMB2", "load printers": "no", "printing": "bsd",
                "printcap name": "/dev/null", "disable spoolss": "yes", "map to guest": "Never",
                "unix password sync": "no", "guest ok": "no", "server string": "Schulserver"}}},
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
                folder(os.path.join(base, "gruppen", group["share"]), 0, group["gid"], 0o2770)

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
                walk(os.path.join(self.data_dir, "gruppen", group["share"]), None, group["gid"], 0o660, 0o2770)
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
                total, largest, size = measure(os.path.join(self.data_dir, "gruppen", group["share"]))
                items.append({"kind": "group", "id": group["id"], "name": group["name"], "bytes": total,
                              "largest": largest, "largest_bytes": size,
                              "largest_by": owner.get(os.path.join(self.data_dir, "gruppen", group["share"]), "")})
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
