"""The settings of the block "Webfilter" of the classroom management: what
the gear in the pane "Alle Geräte" sets. Used by the app (goldfish-classroom),
its root helper, which keeps them (goldfish-classroom-link), and the pupil
device (goldfish_classroom_webfilter_pupil.py).

    {"mode": "block" | "allow",
     "categories": ["ai", "games"],        mode block: lists of the extension
     "block": ["example.net", ...],        mode block: further websites
     "allow": ["wikipedia.org", ...]}      mode allow: the only websites

A website is a domain with all its subdomains, or a domain with a path and
everything below it, as the extension classroom-webfilter reads it
(https://github.com/wi-wissen/classroom-webfilter). The lists of the
categories are the extension's own and kept up to date by it.

The settings stay on the teacher's device, in SETTINGS_FILE (root only);
whether the filter is on is a state of the pupil devices, like the other
blocks, and ends with their restart.
"""

import json
import os
import re
import urllib.parse

SETTINGS_FILE = "/var/lib/goldfish-classroom/webfilter.json"
MODES = ("block", "allow")
CATEGORIES = ("ai", "games")
MAX_SITES = 200
MAX_SITE = 300
DEFAULT = {"mode": "block", "categories": list(CATEGORIES), "block": [],
           "allow": ["wikipedia.org", "klexikon.zum.de", "schulki.de"]}
HOST = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]$")


def site(text):
    """What a person typed or pasted as an entry of the lists ("example.org",
    "example.org/maths"), or None: "https://www.Example.org/a/?b#c" is
    "example.org/a"."""
    if not isinstance(text, str):
        return None
    text = text.strip()
    if not text or len(text) > MAX_SITE or re.search(r"\s", text):
        return None
    if "://" not in text:
        text = "https://" + text
    try:
        parts = urllib.parse.urlsplit(text)
        host = (parts.hostname or "").rstrip(".")
    except ValueError:
        return None
    if parts.scheme not in ("http", "https"):
        return None
    for prefix in ("*.", "www."):
        host = host.removeprefix(prefix)
    try:
        host = host.encode("idna").decode()
    except UnicodeError:
        return None
    if not HOST.match(host):
        return None
    return host + urllib.parse.quote(parts.path.rstrip("/"), safe="/%:@!$&'()*+,;=~-._")


def shown(entry):
    """An entry as people write it (umlauts instead of xn--)."""
    host, slash, path = entry.partition("/")
    try:
        host = host.encode().decode("idna")
    except UnicodeError:
        pass
    return host + slash + urllib.parse.unquote(path)


def clean(settings):
    """SETTINGS with only what is valid, or None if it is none at all."""
    if not isinstance(settings, dict) or settings.get("mode") not in MODES:
        return None

    def listed(key):
        value = settings.get(key)
        return value if isinstance(value, list) else []
    result = {"mode": settings["mode"], "categories": [c for c in CATEGORIES if c in listed("categories")]}
    for key in ("block", "allow"):
        sites = [entry for entry in map(site, listed(key)[:MAX_SITES]) if entry]
        result[key] = list(dict.fromkeys(sites))
    return result


def load(path=SETTINGS_FILE):
    try:
        with open(path, encoding="utf-8") as f:
            return clean(json.load(f)) or clean(DEFAULT)
    except (OSError, ValueError):
        return clean(DEFAULT)


def save(settings, path=SETTINGS_FILE):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = path + ".new"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=1)
    os.replace(tmp, path)
