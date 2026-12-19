"""The import from beste.schule (stage S6 of the school server in
docs/SPEC.md): the admin's sign-in at beste.schule and the download of
the school's groups, teachers and pupils, turned into the rows of the
import of goldfish_accounts (the same preview as a CSV file).

Runs as root only, inside goldfish-server-admin (the app's root helper,
started with pkexec). The shared account schule never sees a token:

- Sign-in: OAuth 2.0 authorization code with PKCE (RFC 7636, S256) for a
  public client, answer on a loopback redirect (RFC 8252):
  http://127.0.0.1:<free port>/callback. The client is registered at
  beste.schule with the redirect "http://127.0.0.1/callback" (without a
  port; beste.schule then accepts any port). Scope "api:read" only.
- The client id: BESTE_SCHULE_CLIENT_ID of school.env (a shared client of
  the project or of the school's fork); if that is empty, the client id
  the school's admin entered in the app (beste-schule.json, root only).
- The tokens live in this process's memory only, from the token exchange
  to the end of the download; never written, never logged, never part of
  an error text. The refresh token is used once if the access token
  expires during the download.
- The API (https://beste.schule/api, JSON): /me (role and rights of the
  signed-in account), /school, /groups (the groups of the current school
  year), /teachers, /group-teachers, /students?include=groups (100 per
  page, every page is fetched). Every person is reduced at once to id,
  first name, last name and group names; phone numbers, e-mail
  addresses, birthdays, tags and every other field are dropped as soon as
  a page is read and are never stored or logged.

Identity: the id beste.schule delivers, kept as the external id with the
source "beste.schule": "student:<id>" or "teacher:<id>" for an account
(the two are counted separately), the group's id for a group. A group
that was renamed at beste.schule is the same group here. Every group of
beste.schule belongs to one school year ("year_id") and /groups delivers
the current year's groups only: in a new school year all groups are new
groups with new ids, and last year's are no longer in the source. A group
marked as meta group (main class, "meta": 1) becomes the class, every
other group a sub-group.

Machine-local, for the VM test with a stand-in server only:
/etc/goldfish/beste-schule-url replaces https://beste.schule (it must
also be HTTPS; certificates are checked against the system's trust).
"""

import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, "/usr/lib/goldfish")

SOURCE = "beste.schule"
DEFAULT_URL = "https://beste.schule"
URL_OVERRIDE = "/etc/goldfish/beste-schule-url"
SCHOOL_ENV = "/usr/share/goldfish/school.env"
SETTINGS = "/var/lib/goldfish-server/beste-schule.json"   # root only: {"client_id"} entered in the app
SCOPE = "api:read"
WAIT_SECONDS = 600          # the sign-in in the browser
HTTP_TIMEOUT = 60
MAX_PAGES = 200             # 20,000 pupils
FULL_ROLES = ("management", "admin")

DONE_PAGE = """<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><title>Schulserver</title></head>
<body style="font-family: sans-serif; margin: 3em">
<h1>{title}</h1><p>{text}</p></body></html>
"""


class SourceError(Exception):
    """A failure with a short German text for the app. Never carries a
    token or an answer of the server."""


def read_env(path=None):
    try:
        import goldfish_common
        return goldfish_common.parse_env_text(goldfish_common.read_text_file(path or SCHOOL_ENV))
    except (ImportError, OSError):
        return {}


def base_url():
    try:
        with open(URL_OVERRIDE, encoding="utf-8") as f:
            url = f.read().strip().rstrip("/")
    except OSError:
        url = ""
    url = url or DEFAULT_URL
    if not url.startswith("https://"):
        raise SourceError("Die Adresse von beste.schule muss mit https:// beginnen.")
    return url


def valid_client_id(text):
    return bool(re.fullmatch(r"[A-Za-z0-9-]{1,100}", text or ""))


def client_id():
    """(client id, from_config): the shared client of school.env wins."""
    configured = read_env().get("BESTE_SCHULE_CLIENT_ID", "").strip()
    if configured:
        return configured, True
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            saved = json.load(f).get("client_id", "")
    except (OSError, ValueError, AttributeError):
        saved = ""
    return (saved if valid_client_id(saved) else ""), False


def save_client_id(text):
    if not valid_client_id(text):
        raise SourceError("Die Client-ID ist ungültig.")
    os.makedirs(os.path.dirname(SETTINGS), mode=0o700, exist_ok=True)
    fd = os.open(SETTINGS + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"client_id": text}, f)
    os.replace(SETTINGS + ".new", SETTINGS)


def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


# --- HTTP ---------------------------------------------------------------------------------

class Client:
    """Requests to beste.schule with the system's certificate trust. Holds
    the tokens of one import in memory."""

    def __init__(self, base, client):
        self.base, self.client = base, client
        self.context = ssl.create_default_context()
        self.access = self.refresh = None
        self.refreshed = 0

    def _open(self, request):
        try:
            with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT, context=self.context) as answer:
                return answer.status, answer.read(64 * 1024 * 1024)
        except urllib.error.HTTPError as error:
            return error.code, b""
        except (urllib.error.URLError, OSError, ValueError):
            raise SourceError("beste.schule ist nicht erreichbar.") from None

    def token(self, form):
        form = dict(form, client_id=self.client)
        request = urllib.request.Request(self.base + "/oauth/token", data=urllib.parse.urlencode(form).encode(),
                                         headers={"Accept": "application/json"}, method="POST")
        status, body = self._open(request)
        if status != 200:
            return False
        try:
            data = json.loads(body)
            self.access = str(data["access_token"])
            self.refresh = str(data.get("refresh_token") or "") or None
        except (ValueError, KeyError, TypeError):
            return False
        return True

    def get(self, path):
        for attempt in (1, 2):
            request = urllib.request.Request(self.base + "/api" + path,
                                             headers={"Accept": "application/json",
                                                      "Authorization": "Bearer " + (self.access or "")})
            status, body = self._open(request)
            if status == 401 and attempt == 1 and self.refresh:
                # The access token expired during the download: once with the refresh token.
                refresh, self.refresh = self.refresh, None
                if self.token({"grant_type": "refresh_token", "refresh_token": refresh, "scope": SCOPE}):
                    self.refreshed += 1
                    continue
            if status == 401:
                raise SourceError("Die Anmeldung bei beste.schule ist abgelaufen.")
            if status == 403:
                raise SourceError("Dieses beste.schule-Konto darf die Daten nicht lesen.")
            if status != 200:
                raise SourceError(f"beste.schule antwortet mit Fehler {status}.")
            try:
                return json.loads(body)
            except ValueError:
                raise SourceError("beste.schule antwortet unverständlich.") from None
        raise SourceError("Die Anmeldung bei beste.schule ist abgelaufen.")

    def pages(self, path, keep):
        """All pages of a list; KEEP(item) reduces each item at once."""
        items, page = [], 1
        separator = "&" if "?" in path else "?"
        while True:
            answer = self.get(f"{path}{separator}page={page}")
            data = answer.get("data") if isinstance(answer, dict) else None
            if not isinstance(data, list):
                raise SourceError("beste.schule antwortet unverständlich.")
            items.extend(keep(item) for item in data if isinstance(item, dict))
            meta = answer.get("meta") if isinstance(answer.get("meta"), dict) else {}
            last = meta.get("last_page") if isinstance(meta.get("last_page"), int) else 1
            del answer, data
            if page >= last:
                return items
            if page >= MAX_PAGES:
                # Never a part of the school: the rest would count as gone.
                raise SourceError("beste.schule liefert zu viele Daten.")
            page += 1

    def forget(self):
        self.access = self.refresh = None


# --- Reducing the answers -----------------------------------------------------------------

def _text(value, limit=100):
    value = "" if value is None else str(value)
    return "".join(c for c in value if c.isprintable()).strip()[:limit]


def keep_group(item):
    return {"id": item.get("id"), "name": _text(item.get("name") or item.get("local_id"), 60),
            "meta": item.get("meta") == 1 or item.get("meta") is True, "year": item.get("year_id")}


def keep_teacher(item):
    return {"id": item.get("id"), "first_name": _text(item.get("forename")), "last_name": _text(item.get("name"))}


def keep_student(item):
    groups = item.get("groups")
    if not isinstance(groups, list):
        groups = item.get("meta_groups") if isinstance(item.get("meta_groups"), list) else []
    return {"id": item.get("id"), "first_name": _text(item.get("forename")), "last_name": _text(item.get("name")),
            "groups": [keep_group(g) for g in groups if isinstance(g, dict)]}


def keep_link(item):
    return {"group": item.get("group_id"), "teacher": item.get("teacher_id")}


def sees_everything(me):
    """True for the roles that see the whole school (Schulleitung, Admin),
    and for a teacher whom the school lets see all groups."""
    role = str(me.get("role") or "")
    teacher = me.get("teacher") if isinstance(me.get("teacher"), dict) else {}
    return role in FULL_ROLES or teacher.get("can_see_groups") == "all"


def year_label(year):
    """(ids, label) of the school year /me names as the current one: the
    label from its first and last day ("2025-26"), for the name of a group
    that is kept after its year."""
    if not isinstance(year, dict):
        return (), ""
    ids = year.get("ids") if isinstance(year.get("ids"), list) else []
    first, last = str(year.get("from") or "")[:4], str(year.get("to") or "")[:4]
    if not (first.isdigit() and last.isdigit()):
        return (), ""
    return tuple(ids) + (year.get("id"),), first if first == last else f"{first}-{last[2:]}"


def build_rows(groups, teachers, links, students, year=((), "")):
    """The import rows of goldfish_accounts (check_rows) and every group as
    {"external_id", "name", "kind"}. People and groups are told apart by
    the ids of beste.schule alone: a row names its groups by their ids."""
    found = {}

    def note(group):
        if group["id"] is None or not group["name"]:
            return None
        external = str(group["id"])
        entry = found.setdefault(external, {"external_id": external, "name": group["name"], "kind": "group",
                                            "year": year[1] if group.get("year") in year[0] else ""})
        if group["meta"]:
            entry["kind"] = "class"
        return external
    for g in groups:
        note(g)
    rows, seen = [], set()
    for s in students:
        refs = [r for r in (note(g) for g in s["groups"]) if r]
        external = f"student:{s['id']}"
        if s["id"] is None or external in seen or not (s["first_name"] or s["last_name"]):
            continue
        seen.add(external)
        rows.append({"external_id": external, "first_name": s["first_name"], "last_name": s["last_name"],
                     "role": "pupil", "group_ids": list(dict.fromkeys(refs))})
    taught = {}
    for link in links:
        if link["group"] is not None and str(link["group"]) in found:
            taught.setdefault(link["teacher"], []).append(str(link["group"]))
    for t in teachers:
        external = f"teacher:{t['id']}"
        if t["id"] is None or external in seen or not (t["first_name"] or t["last_name"]):
            continue
        seen.add(external)
        rows.append({"external_id": external, "first_name": t["first_name"], "last_name": t["last_name"],
                     "role": "teacher", "group_ids": list(dict.fromkeys(taught.get(t["id"], ())))})
    return rows, sorted(found.values(), key=lambda g: (g["name"].lower(), g["name"], g["external_id"]))


def download(client):
    """Everything the import needs, reduced: {"school", "rows", "groups"}."""
    me = client.get("/me").get("data")
    if not isinstance(me, dict):
        raise SourceError("beste.schule antwortet unverständlich.")
    if not sees_everything(me):
        raise SourceError("Dieses beste.schule-Konto sieht nicht alle Klassen. "
                          "Bitte mit einem Konto der Schulleitung anmelden.")
    school = me.get("school") if isinstance(me.get("school"), dict) else {}
    school_name = _text(school.get("name"))
    year = year_label(me.get("year"))
    del me
    if not school_name:
        data = client.get("/school").get("data")
        school_name = _text(data.get("name")) if isinstance(data, dict) else ""
    groups = client.pages("/groups", keep_group)
    teachers = client.pages("/teachers", keep_teacher)
    links = client.pages("/group-teachers", keep_link)
    students = client.pages("/students?include=groups", keep_student)
    rows, kinds = build_rows(groups, teachers, links, students, year)
    return {"school": school_name, "rows": rows, "groups": kinds,
            "counts": {"pupils": sum(1 for r in rows if r["role"] == "pupil"),
                       "teachers": sum(1 for r in rows if r["role"] == "teacher"),
                       "classes": sum(1 for g in kinds if g["kind"] == "class"),
                       "groups": sum(1 for g in kinds if g["kind"] == "group")}}


# --- The sign-in ----------------------------------------------------------------------------

class SignIn:
    """One sign-in and download. start() answers the address for the
    browser; state is "waiting" (for the browser), "loading", "done"
    (result) or "error" (error, a German text)."""

    def __init__(self, client, base=None):
        self.base = base or base_url()
        self.client_id = client
        self.verifier = b64url(secrets.token_bytes(48))
        self.expected = secrets.token_urlsafe(24)
        self.state, self.result, self.error = "waiting", None, ""
        self.refreshed = 0
        self.code = None
        self.lock = threading.Lock()
        sign_in = self

        class Handler(http.server.BaseHTTPRequestHandler):
            timeout = 10    # a local connection that sends nothing must not hold up the answer

            def do_GET(self):
                url = urllib.parse.urlsplit(self.path)
                query = urllib.parse.parse_qs(url.query)
                if url.path != "/callback" or query.get("state", [""])[0] != sign_in.expected:
                    self.answer(404, "Nicht gefunden", "")
                    return
                if "code" in query:
                    self.answer(200, "Anmeldung erfolgreich",
                                "Dieses Fenster kann geschlossen werden.")
                    sign_in.received(query["code"][0], "")
                else:
                    self.answer(200, "Anmeldung abgebrochen", "Dieses Fenster kann geschlossen werden.")
                    sign_in.received(None, "Die Anmeldung bei beste.schule wurde abgebrochen.")

            def answer(self, status, title, text):
                body = DONE_PAGE.format(title=title, text=text).encode()
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass   # the address holds the code: never logged

        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.redirect = f"http://127.0.0.1:{self.server.server_address[1]}/callback"
        challenge = b64url(hashlib.sha256(self.verifier.encode()).digest())
        self.uri = self.base + "/oauth/authorize?" + urllib.parse.urlencode({
            "client_id": self.client_id, "redirect_uri": self.redirect, "response_type": "code",
            "scope": SCOPE, "state": self.expected, "code_challenge": challenge,
            "code_challenge_method": "S256"})
        self.deadline = time.monotonic() + WAIT_SECONDS

    def start(self):
        threading.Thread(target=self._serve, daemon=True).start()
        return self.uri

    def _serve(self):
        self.server.timeout = 1
        while self.state == "waiting":
            if time.monotonic() > self.deadline:
                self._fail("Keine Anmeldung bei beste.schule erhalten.")
                break
            self.server.handle_request()
        self.server.server_close()

    def received(self, code, error):
        with self.lock:
            if self.state != "waiting":
                return
            if error:
                self.state, self.error = "error", error
                return
            self.state = "loading"
        threading.Thread(target=self._load, args=(code,), daemon=True).start()

    def _load(self, code):
        client = Client(self.base, self.client_id)
        try:
            if not client.token({"grant_type": "authorization_code", "code": code,
                                 "redirect_uri": self.redirect, "code_verifier": self.verifier}):
                raise SourceError("beste.schule hat die Anmeldung nicht angenommen.")
            result = download(client)
            self.refreshed = client.refreshed
            with self.lock:
                if self.state == "loading":
                    self.state, self.result = "done", result
        except SourceError as error:
            self._fail(str(error))
        except Exception:   # noqa: BLE001 - a broken answer must not end the helper or show a token
            self._fail("beste.schule antwortet unverständlich.")
        finally:
            client.forget()
            self.verifier = ""

    def _fail(self, text):
        with self.lock:
            if self.state in ("waiting", "loading"):
                self.state, self.error = "error", text

    def cancel(self):
        self._fail("Abgebrochen.")
