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
goldfish_common.problem_text; its "hosts" are all hosts the source needs
(each once: a web filter must let all of them through), and "failed" lists
the ones that failed with their results. Every result other than "ok"
counts as failed, a timeout too.

The configuration package can change the app list (apps.json). Its
entries that the image's list does not have are added to the sources when
the list is read (extend_sources): a further Flathub app to the source
Flathub; a .flatpakref URL as a source named after its host, with the host
of the URL itself and, once the file has been downloaded on the device, the
host of the repository it names. The hosts an app downloads extra data from
are known only for the image's apps (the build asks Flathub for them).

Used by the installer (before it erases the disk) and by goldfish-apps (when
an app could not be installed). As a command:

    goldfish_hosts.py [--role image|apps] [--lang de|en] [--json] [--apps-json FILE]

(--apps-json: the apps.json of the configuration package on the stick.)

prints one line per source with a problem (or "ok: N sources, M hosts"), or
the problems as JSON, and exits with 1 if there is a problem, 2 if the list
of sources is missing.
"""

import concurrent.futures
import hashlib
import json
import os
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from goldfish_common import problem_text  # noqa: E402

HOSTS_FILE = "/usr/share/goldfish/required-hosts.json"
DOWNLOADED_REFS = "/var/lib/goldfish/flatpakrefs"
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


def downloaded_ref_path(url, directory=DOWNLOADED_REFS):
    """Where goldfish-apps keeps the download of a .flatpakref that only
    apps.json names (the hash keeps two sources' files of the same name
    apart)."""
    digest = hashlib.sha256(url.encode()).hexdigest()[:12]
    return os.path.join(directory, f"{digest}-{url.rsplit('/', 1)[-1]}")


def _ref_value(path, key):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith(key + "="):
                    return line[len(key) + 1:].strip()
    except OSError:
        pass
    return ""


def extend_sources(sources, entries, image_list=None):
    """SOURCES (from required-hosts.json) with the entries of the app list
    ENTRIES that the image's list does not have (see the top of this
    file). Returns a new list."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import goldfish_config
    image_entries = set(goldfish_config.image_app_entries(image_list or goldfish_config.IMAGE_APP_LIST))
    sources = json.loads(json.dumps(sources))
    flathub = next((s for s in sources if s.get("role") == "apps"), None)
    for entry in entries:
        if entry in image_entries:
            continue
        if "://" not in entry:
            if flathub is not None and entry not in flathub.setdefault("apps", []):
                flathub["apps"].append(entry)
            continue
        host = urllib.parse.urlsplit(entry).hostname or "?"
        path = downloaded_ref_path(entry)
        app = _ref_value(path, "Name") or entry
        source = next((s for s in sources if s.get("role") == "apps" and s is not flathub
                       and s.get("name") == host), None)
        if source is None:
            source = {"name": host, "role": "apps", "apps": [], "hosts": []}
            sources.append(source)
        source["apps"].append(app)
        urls = [entry]
        repo = _ref_value(path, "Url")
        if repo:
            urls.append(repo.rstrip("/") + "/config")
        for url in urls:
            url_host = urllib.parse.urlsplit(url).hostname
            if url_host and url_host not in [h["host"] for h in source["hosts"]]:
                source["hosts"].append({"host": url_host, "url": url, "expect": 200})
        if flathub is not None and app not in flathub["apps"]:
            # Its runtime usually comes from Flathub.
            flathub["apps"].append(app)
    return sources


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
        failed = []
        for (s, host), (result, status, detail) in zip(jobs, results):
            if s is not source:
                continue
            lines.append(f"{source['name']}: {host['host']} ({host['url']}): {result}"
                         + (f", HTTP {status}" if status else "") + (f": {detail}" if detail else ""))
            if result != "ok" and host["host"] not in [f["host"] for f in failed]:
                failed.append({"host": host["host"], "result": result, "status": status})
        if failed:
            problems.append({
                "kind": "source", "source": source["name"], "role": source.get("role", "apps"),
                "host": failed[0]["host"], "result": failed[0]["result"], "status": failed[0]["status"],
                "hosts": list(dict.fromkeys(h["host"] for h in source.get("hosts", []))), "failed": failed,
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
    if "--apps-json" in args:
        import goldfish_config
        path = args[args.index("--apps-json") + 1]
        with open(path, "rb") as f:
            apps = goldfish_config.parse(os.path.basename(path), f.read()).data
        sources = extend_sources(sources, goldfish_config.effective_app_entries(apps)[0])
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
