#!/usr/bin/python3
"""Checks that a device can reach every source it needs on the internet: the
image registry (system updates), Flathub and every other source of an app
in config/flatpaks.list. A school's web filter that blocks a host, or that
inspects encrypted connections and answers with a certificate of its own, is
the usual reason why one of them fails.

The sources and their hosts are in /usr/share/goldfish/required-hosts.json,
which the image build derives from config/ (build/required-hosts.py: IMAGE
in school.env, flatpaks.list and its .flatpakref files, and the hosts the
apps download extra files from); the installer stick takes the file from the
image. The names of the apps are in /usr/share/goldfish/app-titles.json.

    {"sources": [{"name": "Flathub", "role": "apps", "apps": [app IDs],
                  "hosts": [{"host": "...", "url": "https://...", "expect": 200}]},
                 ...]}

Each host is asked for its URL with one plain GET request, with the usual
certificate checks, without following a redirect, and the HTTP status is
compared with the one the build saw. Host results: "ok", "certificate" (the
certificate was rejected), "dns" (the name was not found), "unreachable" (no
connection, a reset or a timeout), "http" (another HTTP status, for example
a block page). A source with a failing host is a problem in the format of
goldfish_common.problem_text.

Used by the installer (before it erases the disk) and by goldfish-apps (when
an app could not be installed). As a command:

    goldfish_hosts.py [--role image|apps] [--lang de|en] [--json]

prints one line per source with a problem (or "ok: N sources, M hosts"), or
the problems as JSON, and exits with 1 if there is a problem, 2 if the list
of sources is missing.
"""

import concurrent.futures
import json
import os
import socket
import ssl
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from goldfish_common import problem_text  # noqa: E402

HOSTS_FILE = "/usr/share/goldfish/required-hosts.json"
TITLES_FILE = "/usr/share/goldfish/app-titles.json"
TIMEOUT = 8  # seconds per host; all hosts are asked at the same time


def load_sources(path=HOSTS_FILE):
    """The sources of required-hosts.json; None if the file is missing."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f).get("sources", [])
    except (OSError, ValueError, AttributeError):
        return None


def load_titles(path=TITLES_FILE):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def classify(error):
    """The result for an exception of urllib."""
    reason = getattr(error, "reason", error)
    if isinstance(reason, ssl.SSLCertVerificationError) or isinstance(error, ssl.SSLCertVerificationError):
        return "certificate"
    if isinstance(reason, socket.gaierror):
        return "dns"
    return "unreachable"


def check_host(entry, timeout=TIMEOUT):
    """Asks one host. Returns (result, HTTP status, detail)."""
    opener = urllib.request.build_opener(
        NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    request = urllib.request.Request(entry["url"], method="GET",
                                     headers={"User-Agent": "goldfish-os-host-check"})
    try:
        with opener.open(request, timeout=timeout) as response:
            status = response.status
            response.read(1024)
    except urllib.error.HTTPError as error:
        status = error.code  # also 3xx: redirects are not followed
    except (urllib.error.URLError, OSError, ValueError) as error:
        return classify(error), 0, str(getattr(error, "reason", error))
    expected = int(entry.get("expect") or 200)
    if status == expected or (200 <= status < 400 and 200 <= expected < 400):
        return "ok", status, ""
    return "http", status, f"HTTP {status}, expected {expected}"


def check_sources(sources, titles=None, app_ids=None, role=None, timeout=TIMEOUT):
    """Asks every host of the sources at the same time (only the sources of
    ROLE, or that one of APP_IDS needs, if given). Returns (problems, number
    of hosts asked, log lines)."""
    titles = titles if titles is not None else load_titles()
    chosen = [s for s in sources
              if (role is None or s.get("role") == role)
              and (app_ids is None or set(s.get("apps", [])) & set(app_ids))]
    jobs = [(s, h) for s in chosen for h in s.get("hosts", [])]
    if not jobs:
        return [], 0, []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        results = list(pool.map(lambda job: check_host(job[1], timeout), jobs))
    problems, lines = [], []
    for source in chosen:
        failed = None
        for (s, host), (result, status, detail) in zip(jobs, results):
            if s is not source:
                continue
            lines.append(f"{source['name']}: {host['host']} ({host['url']}): {result}"
                         + (f", HTTP {status}" if status else "") + (f": {detail}" if detail else ""))
            if result != "ok" and failed is None:
                failed = (host["host"], result, status)
        if failed:
            problems.append({
                "kind": "source", "source": source["name"], "role": source.get("role", "apps"),
                "host": failed[0], "result": failed[1], "status": failed[2],
                "hosts": [h["host"] for h in source.get("hosts", [])],
                "apps": [titles.get(a) or {"C": a.rsplit(".", 1)[-1]} for a in source.get("apps", [])],
            })
    return problems, len(jobs), lines


def main(args):
    german = "--lang" in args and args[args.index("--lang") + 1].startswith("de")
    role = args[args.index("--role") + 1] if "--role" in args else None
    sources = load_sources()
    if sources is None:
        print(f"{HOSTS_FILE} is missing", file=sys.stderr)
        return 2
    problems, count, lines = check_sources(sources, role=role)
    for line in lines:
        print(line, file=sys.stderr)
    if "--json" in args:
        json.dump(problems, sys.stdout, ensure_ascii=False)
        print()
    elif problems:
        for problem in problems:
            print(problem_text(problem, german))
    else:
        print(f"ok: {count} hosts")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
