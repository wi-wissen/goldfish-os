#!/usr/bin/python3
"""A stand-in for beste.schule in the VM test of stage S6 of the school
server (server-bestschule-test.sh): the OAuth 2.0 sign-in with PKCE for a
public client and the API answers the import reads, in the shapes recorded
from the real service (December 2026), with invented people.

    beste-schule-standin.py PORT CERT KEY DIR

Serves HTTPS on 127.0.0.1:PORT. DIR/scenario.json is read at every request:

    {"clients": ["4711"],     client ids it knows (others: 401 invalid_client)
     "year": 1 | 2,           year 2: every group has a new id (as at
                              beste.schule, where a group belongs to one
                              school year), the names stay
     "changed": false,        true: class 5b is renamed to 5c (same id), Noah
                              Gans left, Lina Becker is now Becker-Ross
     "role": "management",    "teacher" with can_see_groups "own": a user
                              who does not see the whole school
     "expire_after": 0,       an access token answers 401 after this many API
                              requests (0: never)
     "refresh": true}         false: the refresh grant is refused

It writes DIR/requests.log (method, path, grant and status; never a token
or code) and DIR/tokens.txt (every token it issued, so that the test can
look for them on the server's disk and in its logs).

/oauth/authorize answers at once with the redirect to the loopback address,
as if the person had signed in and pressed "Erlauben"; the test plays the
browser with curl. Like beste.schule, a registered client accepts
http://127.0.0.1:<any port>/callback, nothing else.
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
import urllib.parse

PER_PAGE = 4           # beste.schule: 100; small here so that the pupils need three pages

SCHOOL = {"id": 4100, "name": "Demoschule am Teich", "type": "Gymnasium", "street": "Teichweg",
          "street_nr": "1", "postal_code": "00000", "city": "Teichstadt", "email": None}

# Group: (name, meta); ids are per school year as at beste.schule.
# 11bio1 and 11BIO1 are two courses, as at the real service (names that differ by case only).
# Chor and chor: two groups; the one with the higher id gets the folder "chor 2".
GROUPS = [("5a", 1), ("5b", 1), ("6a", 1), ("5EN1", 0), ("6LA", 0), ("Chor", 0), ("Schülerzeitung", 0),
          ("11bio1", 0), ("11BIO1", 0), ("chor", 0)]
TEACHERS = [(9001, "Ck", "Clara", "Kühn", ["5a", "5EN1", "Chor"]),
            (9002, "Bt", "Tobias", "Brandt", ["5b", "6a", "6LA"]),
            (9003, "So", "Ida", "Sommer", [])]
STUDENTS = [(101, "Paul", "Abend", ["5a", "5EN1", "Chor"]),
            (102, "Lina", "Becker", ["5a", "5EN1"]),
            (103, "Mats", "Claasen", ["5b"]),
            (104, "Ella", "Dorn", ["5b", "chor"]),
            (105, "Jonas", "Eckert", ["6a", "6LA"]),
            (106, "Mia", "Feld", ["6a", "6LA", "Schülerzeitung", "11BIO1"]),
            (107, "Noah", "Gans", ["6a"]),
            (108, "Lea", "Hahn", ["Schülerzeitung", "11bio1"]),
            (109, "Tim", "Ilse", ["5b"])]
# Sensitive fields beste.schule delivers and the import must drop; the test
# looks for these markers on the server.
SENSITIVE_PHONE = "+49 170 5550"
SENSITIVE_TAG = "Nachteilsausgleich-Marker"


def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class State:
    def __init__(self, directory):
        self.dir = directory
        self.lock = threading.Lock()
        self.codes, self.access, self.refresh = {}, {}, {}

    def scenario(self):
        try:
            with open(os.path.join(self.dir, "scenario.json"), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        return {"clients": [str(c) for c in data.get("clients", ["4711"])], "year": int(data.get("year", 1)),
                "changed": bool(data.get("changed", False)),
                "role": data.get("role", "management"), "expire_after": int(data.get("expire_after", 0)),
                "refresh": bool(data.get("refresh", True))}

    def log(self, text):
        with open(os.path.join(self.dir, "requests.log"), "a", encoding="utf-8") as f:
            f.write(text + "\n")

    def issue(self, client):
        access, refresh = secrets.token_urlsafe(40), secrets.token_urlsafe(40)
        self.access[access] = {"client": client, "used": 0}
        self.refresh[refresh] = client
        fd = os.open(os.path.join(self.dir, "tokens.txt"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as f:
            f.write(access + "\n" + refresh + "\n")
        return {"token_type": "Bearer", "expires_in": 7200, "access_token": access, "refresh_token": refresh,
                "scope": "api:read"}


def renamed(name, changed):
    return "5c" if changed and name == "5b" else name


def year_groups(year, changed):
    offset = 284000 + year * 100
    return [{"id": offset + n, "local_id": renamed(name, changed), "name": renamed(name, changed), "meta": meta,
             "level_id": 3800 + n, "year_id": 2900 + year, "tags": []} for n, (name, meta) in enumerate(GROUPS)]


def students(changed):
    people = []
    for sid, first, last, groups in STUDENTS:
        if changed and sid == 107:
            continue                                # left the school
        if changed and sid == 102:
            last = "Becker-Ross"
        people.append((sid, first, last, [renamed(g, changed) for g in groups]))
    return people


def student_json(person, year, changed, include_groups):
    sid, first, last, names = person
    by_name = {g["name"]: g for g in year_groups(year, changed)}
    groups = [by_name[n] for n in names]
    item = {"id": sid, "forename": first, "nickname": first, "name": last, "gender": "diverse",
            "birthday": "2014-05-0" + str(sid % 9 + 1), "is_adult": 0, "phone": f"{SENSITIVE_PHONE}{sid}",
            "email": None, "meta_groups": [g for g in groups if g["meta"] == 1],
            "tags": [{"id": 77, "local_id": "NA", "name": SENSITIVE_TAG, "hide": 0, "for": "teacher",
                      "taggable": "student"}], "notes_count": 2}
    if include_groups:
        item["groups"] = groups
        item["local_id"] = f"00000000-0000-4000-8000-{sid:012d}"
    return item


def paged(items, page, base):
    last = max(1, (len(items) + PER_PAGE - 1) // PER_PAGE)
    chunk = items[(page - 1) * PER_PAGE:page * PER_PAGE]

    def link(n):
        return f"{base}page={n}" if 1 <= n <= last else None
    return {"data": chunk,
            "links": {"first": link(1), "last": link(last), "prev": link(page - 1), "next": link(page + 1)},
            "meta": {"current_page": page, "from": (page - 1) * PER_PAGE + 1 if chunk else None,
                     "last_page": last, "path": base.rstrip("?&"), "per_page": PER_PAGE,
                     "to": (page - 1) * PER_PAGE + len(chunk) if chunk else None, "total": len(items)}}


def make_handler(state):
    class Handler(http.server.BaseHTTPRequestHandler):
        def send_json(self, status, data, extra=None):
            body = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            query = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
            scenario = state.scenario()
            if url.path == "/oauth/authorize":
                return self.authorize(query, scenario)
            if url.path.startswith("/api/"):
                return self.api(url.path[4:], query, scenario)
            self.send_json(404, {"message": "Not Found"})

        def authorize(self, query, scenario):
            redirect = query.get("redirect_uri", "")
            if query.get("client_id") not in scenario["clients"] or \
                    not re.fullmatch(r"http://127\.0\.0\.1(:[0-9]{1,5})?/callback", redirect):
                state.log("GET /oauth/authorize 401 invalid_client")
                return self.send_json(401, {"error": "invalid_client", "message": "Client authentication failed"})
            if query.get("response_type") != "code" or query.get("scope") != "api:read" or \
                    query.get("code_challenge_method") != "S256" or not query.get("code_challenge") or \
                    not query.get("state"):
                state.log("GET /oauth/authorize 400 invalid_request")
                return self.send_json(400, {"error": "invalid_request"})
            code = secrets.token_urlsafe(30)
            with state.lock:
                state.codes[code] = {"client": query["client_id"], "redirect": redirect,
                                     "challenge": query["code_challenge"]}
            state.log("GET /oauth/authorize 302")
            location = redirect + "?" + urllib.parse.urlencode({"code": code, "state": query["state"]})
            self.send_response(302)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self):
            if urllib.parse.urlsplit(self.path).path != "/oauth/token":
                return self.send_json(404, {"message": "Not Found"})
            length = int(self.headers.get("Content-Length") or 0)
            form = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(length).decode()).items()}
            scenario = state.scenario()
            grant = form.get("grant_type", "")
            with state.lock:
                if grant == "authorization_code":
                    entry = state.codes.pop(form.get("code", ""), None)
                    verifier = form.get("code_verifier", "")
                    good = entry and entry["client"] == form.get("client_id") and \
                        entry["redirect"] == form.get("redirect_uri") and \
                        b64url(hashlib.sha256(verifier.encode()).digest()) == entry["challenge"]
                    if not good:
                        state.log("POST /oauth/token authorization_code 400")
                        return self.send_json(400, {"error": "invalid_grant"})
                    state.log("POST /oauth/token authorization_code 200")
                    return self.send_json(200, state.issue(entry["client"]), {"Cache-Control": "no-store"})
                if grant == "refresh_token":
                    client = state.refresh.pop(form.get("refresh_token", ""), None)
                    if not scenario["refresh"] or client is None or client != form.get("client_id"):
                        state.log("POST /oauth/token refresh_token 400")
                        return self.send_json(400, {"error": "invalid_grant"})
                    state.log("POST /oauth/token refresh_token 200")
                    return self.send_json(200, state.issue(client), {"Cache-Control": "no-store"})
            state.log(f"POST /oauth/token {grant[:30]} 400")
            self.send_json(400, {"error": "unsupported_grant_type"})

        def api(self, path, query, scenario):
            header = self.headers.get("Authorization", "")
            token = header[7:] if header.startswith("Bearer ") else ""
            request = path + ("?" + urllib.parse.urlencode(query) if query else "")
            with state.lock:
                entry = state.access.get(token)
                if entry is not None:
                    entry["used"] += 1
                    if scenario["expire_after"] and entry["used"] > scenario["expire_after"]:
                        entry = None
            if entry is None:
                state.log(f"GET /api{request} 401")
                return self.send_json(401, {"message": "Unauthenticated."})
            year, changed = scenario["year"], scenario["changed"]
            full = scenario["role"] != "teacher"
            page = int(query.get("page", "1") or 1)
            status, data = 200, None
            if path == "/me":
                data = {"data": {"id": 5001, "username": "sl1", "email": None, "phone_private": f"{SENSITIVE_PHONE}0",
                                 "role": scenario["role"],
                                 "teacher": {"id": 9001, "local_id": "Ck", "forename": "Clara", "name": "Kühn",
                                             "can_self_assign_groups": 1, "can_see_groups": "all" if full else "own",
                                             "tags": []},
                                 "school": {"id": SCHOOL["id"], "name": SCHOOL["name"]},
                                 "year": {"id": 2900 + year, "ids": [2900 + year], "name": f"Schuljahr 202{4 + year}/2{5 + year}",
                                          "from": f"202{4 + year}-08-01", "to": f"202{5 + year}-07-31"}},
                        "meta": {"version": "0.3"}}
            elif path == "/school":
                data = {"data": SCHOOL, "meta": {"version": "0.3"}}
            elif path == "/groups":
                groups = year_groups(year, changed)
                if not full:
                    groups = [g for g in groups if g["name"] in [renamed(n, changed) for n in TEACHERS[0][4]]]
                data = {"data": groups, "meta": {"version": "0.3"}}
            elif path == "/teachers":
                items = [{"id": t, "local_id": short, "forename": first, "name": last,
                          "tags": [{"id": 2189, "local_id": "KLL", "name": "Klassenlehrer", "hide": 0,
                                    "for": "teacher", "taggable": "teacher"}]}
                         for t, short, first, last, _g in TEACHERS]
                data = paged(items, page, "https://beste-schule.test/api/teachers?")
            elif path == "/group-teachers":
                by_name = {g["name"]: g["id"] for g in year_groups(year, changed)}
                data = {"data": [{"id": None, "group_id": by_name[renamed(g, changed)], "teacher_id": t,
                                  "can_manage_group": None, "tags": [], "source": "time_table_lessons"}
                                 for t, _s, _f, _l, groups in TEACHERS for g in groups]}
            elif path == "/students":
                people = students(changed)
                if not full:
                    people = [p for p in people if set(p[3]) & set(TEACHERS[0][4])]
                items = [student_json(p, year, changed, query.get("include") == "groups") for p in people]
                base = "https://beste-schule.test/api/students?" + \
                    ("include=groups&" if query.get("include") == "groups" else "")
                data = paged(items, page, base)
            else:
                status, data = 404, {"message": "Not Found"}
            state.log(f"GET /api{request} {status}")
            self.send_json(status, data)
    return Handler


def main():
    port, cert, key, directory = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
    state = State(directory)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), make_handler(state))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    print(f"beste.schule stand-in on https://127.0.0.1:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
