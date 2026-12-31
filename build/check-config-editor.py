#!/usr/bin/python3
"""Checks the configuration editor against the installer's own checks
(system/usr/lib/goldfish/goldfish_config.py).

The editor carries a JavaScript port of the Python checks
(site/assets/config-core.js), so that it can show the problems of a file
while it is filled in: in the editor with all files, installer/stick/config-editor.html
(where build/site-docs.py inlines it), and in the editor of each file's
documentation page. This check runs the script as the editor page carries
it (the <script id="goldfish-core"> block) in Node with a set of files and
fails on any difference:

- every file: the problems (file, line, English and German text) of the
  page and of goldfish_config.parse/check_document are the same;
- every file the page can read: the file the page writes from it holds the
  same data (key order and number types included; netdrives.json as the
  bare list of the time before "version" is written as {"version": 1,
  "services": [...]}), and the Python checks
  find exactly the problems the page finds in it;
- every example in installer/stick/examples/: opened and written again
  unchanged, byte for byte;
- a ZIP the page builds holds the files unchanged;
- a school key the page generates (classroom.json, Web Crypto in Node) is
  read by ssh-keygen, which derives the same public key, and the page's
  fingerprint is ssh-keygen's;
- a pairing key the page generates (server.json) is 32 bytes in base64
  and passes the checks.

It also checks that the editor makes no request of any kind: no external
script, style, font or picture in installer/stick/config-editor.html, no network call
in its script or in the scripts of the documentation pages
(site/assets/config-*.js), and a Content-Security-Policy whose hashes match
the inline scripts and styles (written by build/site-docs.py, which also
checks that the page is the current build of its parts).

Needs node and ssh-keygen. Run from anywhere: python3 build/check-config-editor.py
"""

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(REPO, "installer/stick/config-editor.html")
EXAMPLES = os.path.join(REPO, "installer/stick/examples")

sys.path.insert(0, os.path.join(REPO, "system/usr/lib/goldfish"))
import goldfish_config as gc  # noqa: E402

problems = []


# --- The page makes no requests ------------------------------------------------------

def csp_of(page):
    hashes = lambda blocks: " ".join(
        "'sha256-" + base64.b64encode(hashlib.sha256(b.encode()).digest()).decode() + "'" for b in blocks)
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", page, re.S)
    styles = re.findall(r"<style[^>]*>(.*?)</style>", page, re.S)
    return (f"default-src 'none'; script-src {hashes(scripts)}; style-src {hashes(styles)}; "
            "img-src data:; base-uri 'none'; form-action 'none'")


with open(PAGE, encoding="utf-8") as f:
    page = f.read()
policy = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', page)
if not policy or policy.group(1) != csp_of(page):
    problems.append("the Content-Security-Policy does not match the inline script and style; "
                    "run python3 build/site-docs.py")
for tag in re.findall(r"<(?:script|link|img|iframe|object|embed|source|audio|video)\b[^>]*>", page):
    if re.search(r"\b(?:src|href|srcset)\s*=", tag) and tag != '<link rel="icon" href="data:,">':
        problems.append(f"the page loads something: {tag}")
for word in ("fetch(", "XMLHttpRequest", "WebSocket", "EventSource", "sendBeacon", "importScripts",
             "import(", "Worker(", "new Image", "@import", "url(", "localStorage", "sessionStorage",
             "indexedDB", "document.cookie", "showSaveFilePicker", "showOpenFilePicker"):
    if word in page:
        problems.append(f"the page uses {word}")
    for script in ("config-core.js", "config-editor.js", "config-page.js"):
        with open(os.path.join(REPO, "site/assets", script), encoding="utf-8") as f:
            if word in f.read():
                problems.append(f"site/assets/{script} uses {word}")
core = re.search(r'<script id="goldfish-core">(.*?)</script>', page, re.S).group(1)


# --- The files ---------------------------------------------------------------------------

def j(text):
    return text.encode()


CASES = [
    # device.json
    ("device.json", j('{"version": 1, "room": "r204", "number": "07"}')),
    ("device.json", j('{"room": "r204", "number": "07"}')),
    ("device.json", j('{"version": 2, "room": "r204", "number": "07"}')),
    ("device.json", j('{"version": "1", "room": "r204", "number": "07"}')),
    ("device.json", j('{"version": "it\'s", "room": "r204", "number": "07"}')),
    ("device.json", j('{"version": true, "room": "r204", "number": "07"}')),
    ("device.json", j('{"version": 1.0, "room": "r204", "number": "07"}')),
    ("device.json", j('{"version": 2.0, "room": "a", "number": "1"}')),
    ("device.json", j('{"version": 1.5e20, "room": "a", "number": "1"}')),
    ("device.json", j('{"version": 1e-7, "room": "a", "number": "1"}')),
    ("device.json", j('{"version": [1, "zwei", null, {"a": false}], "room": "a", "number": "1"}')),
    ("device.json", j('{"version": "\\u00e4\\u200b\\t\\u0001", "room": "a", "number": "1"}')),
    ("device.json", j('[]')),
    ("device.json", j('"device"')),
    ("device.json", j('{"version": 1, "room": "r204", "number": "07", "name": "x"}')),
    ("device.json", j('{"version": 1}')),
    ("device.json", j('{"version": 1, "room": 204, "number": ""}')),
    ("device.json", j('{"version": 1, "room": "R 2", "number": "0-7"}')),
    ("device.json", j('{"version": 1, "room": " R204 ", "number": "07\\u001f"}')),
    ("device.json", j('{"version": 1, "room": "' + "a" * 40 + '", "number": "' + "1" * 23 + '"}')),
    ("device.json", j('{"version": 1, "room": "\\u00e4", "number": "\\ufeff1"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "role": "teacher"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "role": "pupil"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "role": "Teacher"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "role": true}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "role": " "}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "login": "screen"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "updates": "stable"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "updates": "testing"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "updates": "2026.12.20.1"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "updates": "2026.12.20.1\\n"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "updates": "2026.12.20.0"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "updates": "Stable"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "updates": ""}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "updates": 2026}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "role": "teacher", "login": "automatic"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "login": "Screen"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "login": false}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "daily_restart": "on"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "daily_restart": "school"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "daily_restart": true}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "daily_restart": "yes"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "keep_files": {"keep": "on", "session_mb": 500, "days": 14, "disk_percent": 10}}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "keep_files": {"keep": "school"}}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "keep_files": {"keep": "yes", "session_mb": 0, "days": 366, "disk_percent": 51}}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "keep_files": "on"}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "keep_files": {"days": "14", "weeks": 2}}')),
    ("DEVICE.JSON.txt", j('{"version": 1, "room": "r1", "number": "1"}')),
    # network.json
    ("network.json", j('{"version": 1}')),
    ("network.json", j('{"version": 1, "wifi": "School"}')),
    ("network.json", j('{"version": 1, "wifi": {}}')),
    ("network.json", j('{"version": 1, "wifi": {"ssid": "' + "\u00e4" * 17 + '", "hidden": "yes"}}')),
    ("network.json", j('{"version": 1, "wifi": {"ssid": "' + "\u00e4" * 16 + '", "hidden": false, "band": 5}}')),
    ("network.json", j('{"version": 1, "wifi": {"ssid": "  "}, "proxy": null}')),
    ("network.json", j('{"version": 1, "wifi": {"ssid": "S", "password": "abc"}}')),
    ("network.json", j('{"version": 1, "wifi": {"ssid": "S", "password": ""}}')),
    ("network.json", j('{"version": 1, "wifi": {"ssid": "S", "password": "' + "x" * 64 + '"}}')),
    ("network.json", j('{"version": 1, "wifi": {"ssid": "S", "password": "\\ud83d\\ude00\\ud83d\\ude00\\ud83d\\ude00\\ud83d\\ude00"}}')),
    ("network.json", j('{"version": 1, "wifi": {"ssid": "S", "password": 12345678}}')),
    # admin.json
    ("admin.json", j('{"version": 1, "password": "change-me"}')),
    ("admin.json", j('{"version": 1, "password": "geheim"}')),
    ("admin.json", j('{"version": 1, "password": "elf-zeichen"}')),
    ("admin.json", j('{"version": 1, "password": "zwoelf-stark"}')),
    ("admin.json", j('{"version": 1, "password": "\\ud83d\\ude00\\ud83d\\ude00\\ud83d\\ude00\\ud83d\\ude00\\ud83d\\ude00\\ud83d\\ude00"}')),
    ("admin.json", j('{"version": 1, "password": 5}')),
    ("admin.json", j('{"version": 1, "password": "zwoelf-stark", "root_password": "zwoelf-starke"}')),
    ("admin.json", j('{"version": 1, "password": "zwoelf-stark", "root_password": "zwoelf-stark"}')),
    ("admin.json", j('{"version": 1, "root_password": "zwoelf-stark"}')),
    ("admin.json", j('{"version": 1, "root_password": "elf-zeichen"}')),
    ("admin.json", j('{"version": 1, "password": "change-me", "root_password": "change-me"}')),
    ("admin.json", j('{"version": 1, "password": "zwoelf-stark", "root_password": 5}')),
    ("admin.json", j('{"version": 1, "password": "zwoelf-stark", "root_password": ""}')),
    ("admin.json", j('{"version": 1, "password": ""}')),
    ("admin.json", j('{"version": 1}')),
    ("admin.json", j('{"version": 1, "admin_password": "x", "wifi_password": "y"}')),
    # apps.json
    ("apps.json", j('{"version": 1, "apps": ["org.gnome.Calculator"], "add": []}')),
    ("apps.json", j('{"version": 1, "add": "org.gnome.Calculator", "remove": [5, null]}')),
    ("apps.json", j('{"version": 1, "add": ["notanid", "org.gnome.Calculator\\n", "org.gnome.Calculator ", "a.b"]}')),
    ("apps.json", j('{"version": 1, "add": ["https://example.org/a.flatpakref", "http://example.org/a.flatpakref",'
                    ' "https:///a.flatpakref", "https://example.org/a.txt", "HTTPS://EXAMPLE.ORG/A.flatpakref",'
                    ' "ftp://x/a.flatpakref", "https://example.org/a.flatpakref?x=1"]}')),
    ("apps.json", j('{"version": 1, "apps": []}')),
    # desktop.json
    ("desktop.json", j('{"version": 1, "bookmarks": "x", "wallpaper": 5, "pointer": "fast"}')),
    ("desktop.json", j('{"version": 1, "bookmarks": [5, {"title": ""}, {"title": "A", "url": "ftp://x", "icon": 1},'
                       ' {"title": "B", "url": "https://a b"}, {"title": "C", "url": "https://x\\n"},'
                       ' {"title": "D", "url": "http://\\u00a0x"}]}')),
    ("desktop.json", j('{"version": 1, "wallpaper": "pics/a.jpg"}')),
    ("desktop.json", j('{"version": 1, "wallpaper": ".hidden.jpg"}')),
    ("desktop.json", j('{"version": 1, "wallpaper": "a\\\\b.png", "pointer": {"touchpad_speed": 2, "mouse_speed": true}}')),
    ("desktop.json", j('{"version": 1, "pointer": {"touchpad_speed": "0.5", "mouse_speed": -1, "scroll": 1}}')),
    ("desktop.json", j('{"version": 1, "pointer": {"touchpad_speed": 1.0, "mouse_speed": -0.0}}')),
    ("desktop.json", j('{"version": 1, "pointer": {"touchpad_speed": NaN, "mouse_speed": -Infinity}}')),
    ("desktop.json", j('{"version": 1, "pointer": {"touchpad_speed": 1e-5, "mouse_speed": 0.00012}}')),
    ("desktop.json", j('{"version": 1, "bookmarks": [], "pointer": {}}')),
    ("desktop.json", j('{"version": 1, "layout": "dock"}')),
    ("desktop.json", j('{"version": 1, "daily_restart": "on"}')),
    ("desktop.json", j('{"version": 1, "keep_files": {"keep": "on", "days": 7.0}}')),
    ("desktop.json", j('{"version": 1, "keep_files": {"keep": "off", "days": 7.5, "session_mb": true, "disk_percent": NaN}}')),
    ("desktop.json", j('{"version": 1, "keep_files": {"keep": "school", "session_mb": 1e2, "days": 1e400}}')),
    ("desktop.json", j('{"version": 1, "keep_files": {}}')),
    ("desktop.json", j('{"version": 1, "account_name": "Schule"}')),
    ("desktop.json", j('{"version": 1, "account_name": "Bücherei Süd 2"}')),
    ("desktop.json", j('{"version": 1, "account_name": ""}')),
    ("desktop.json", j('{"version": 1, "account_name": " Schule"}')),
    ("desktop.json", j('{"version": 1, "account_name": "Schule\\n"}')),
    ("desktop.json", j('{"version": 1, "account_name": "a:b"}')),
    ("desktop.json", j('{"version": 1, "account_name": "a, b & c"}')),
    ("desktop.json", j('{"version": 1, "account_name": 7}')),
    ("desktop.json", json.dumps({"version": 1, "account_name": "x" * 40}).encode()),
    ("desktop.json", json.dumps({"version": 1, "account_name": "x" * 41}).encode()),
    ("desktop.json", json.dumps({"version": 1, "account_name": "\U0001F41F" * 40}).encode()),
    ("desktop.json", j('{"version": 1, "daily_restart": "school"}')),
    ("desktop.json", j('{"version": 1, "daily_restart": false}')),
    ("desktop.json", j('{"version": 1, "layout": "Dock", "pointer": {"mouse_speed": 0.5}}')),
    ("desktop.json", j('{"version": 1, "layout": ["dock"]}')),
    ("desktop.json", j('{"version": 1, "appearance": {"style": "dark", "accent": "teal", "wallpaper": "beach"}}')),
    ("desktop.json", j('{"version": 1, "appearance": {"style": "Dark", "accent": "black", "wallpaper": "../x.jpg", "font": 1}}')),
    ("desktop.json", j('{"version": 1, "appearance": {"style": "", "accent": 3, "wallpaper": "beach\\n"}}')),
    ("desktop.json", j('{"version": 1, "appearance": "dark"}')),
    ("desktop.json", j('{"version": 1, "appearance": {}}')),
    # rooms.json
    ("rooms.json", j('{"version": 1, "printers": "x", "rooms": {}, "default_printers": "Room-1"}')),
    ("rooms.json", j('{"version": 1, "printers": [5, {"name": "A b", "uri": "http://x/ipp"}, {"uri": "ipp://"},'
                     ' {"name": "P1", "uri": "IPPS://HOST:631/x", "description": 5, "location": "", "model": "x"},'
                     ' {"name": "p1", "uri": "ipp://h"}, {"name": "' + "p" * 65 + '", "uri": "ipp://h"}]}')),
    ("rooms.json", j('{"version": 1, "printers": [{"name": "P1", "uri": "ipp://h"}], "rooms": [5, {"printers": []},'
                     ' {"name": "R 1"}, {"name": "r1", "printers": ["p1", "P2", 7]}, {"name": " R1 "},'
                     ' {"name": "r2", "printers": "P1", "teacher_pc": "r2-01", "1": 2}], "default_printers": ["P3", null]}')),
    ("rooms.json", j('{"version": 1, "rooms": [{"name": ""}, {"name": "lab", "printers": []}], "colour": "red"}')),
    ("rooms.json", j('{"version": 1}')),
    ("rooms.json", j('{"version": 1, "only_released_printers": true}')),
    ("rooms.json", j('{"version": 1, "only_released_printers": "yes", "printers": []}')),
    # netdrives.json
    ("netdrives.json", j('{}')),
    ("netdrives.json", j('[]')),
    ("netdrives.json", j('[5, {"name": "A"}, {"drives": [], "letter": "H"}, {"name": "A", "domain": "-bad", "drives": "x"}]')),
    ("netdrives.json", j('[{"name": "S", "domain": "SCHOOL.example", "drives": [5, {"name": "", "url": 1},'
                         ' {"name": "a", "url": "smb://h/my files"}, {"name": "b", "url": "smb://h/{users}"},'
                         ' {"name": "c", "url": "http://h/x"}, {"name": "d", "url": "smb://me@h/x"},'
                         ' {"name": "e", "url": "smb://h/x?y"}, {"name": "f", "url": "davs://h/x#y"},'
                         ' {"name": "g", "url": "smb://h:abc/x"}, {"name": "h", "url": "smb://h:99999/x"},'
                         ' {"name": "i", "url": "dav://h:8080/{user}/"}, {"name": "j", "url": "SMB://H/{user}$"},'
                         ' {"name": "k", "url": "smb:///x"}, {"name": "l", "url": "smb://h/x\\u2003"}]}]')),
    ("netdrives.json", j('[{"name": "S", "domain": "' + "d" * 65 + '", "drives": [{"name": "a", "url": "smb://h/a"}]}]')),
    # server.json
    ("server.json", j('{"version": 1, "key": "generate-me", "server": "r12-01"}')),
    ("server.json", j('{"version": 1, "key": "' + "A" * 43 + '="}')),
    ("server.json", j('{"version": 1, "key": " ' + "q3J0Xo8m2v1cW9yZbT5nLr6uE4aK7sPdH0fGjMiNlOw=" + '\\n", "server": " R12-01 "}')),
    ("server.json", j('{"version": 1, "key": "OurSchool2026"}')),
    ("server.json", j('{"version": 1, "key": "' + "A" * 44 + '"}')),
    ("server.json", j('{"version": 1, "key": 5, "server": "r12"}')),
    ("server.json", j('{"version": 1, "server": "r12-01"}')),
    ("server.json", j('{"version": 1, "key": "' + "A" * 43 + '=", "server": "r 12-01", "caches": []}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "server": true, "cache": false}')),
    ("device.json", j('{"version": 1, "room": "r1", "number": "1", "server": "yes", "cache": 1}')),
    # classroom.json (keys made here, see KEYS below)
    ("classroom.json", j('{"version": 1, "private_key": "generate-me"}')),
    ("classroom.json", j('{"version": 1, "private_key": " generate-me\\n"}')),
    ("classroom.json", j('{"version": 1, "private_key": ""}')),
    ("classroom.json", j('{"version": 1, "private_key": 5}')),
    ("classroom.json", j('{"version": 1, "public_key": "x"}')),
    ("classroom.json", j('{"version": 1, "private_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIA"}')),
    ("classroom.json", j('{"version": 1, "private_key": "-----BEGIN OPENSSH PRIVATE KEY-----\\nab\u00e4c\\n'
                         '-----END OPENSSH PRIVATE KEY-----\\n"}')),
    ("classroom.json", j('{"version": 1, "private_key": "-----BEGIN OPENSSH PRIVATE KEY-----\\nAAAA\\n'
                         '-----END OPENSSH PRIVATE KEY-----"}')),
    ("classroom.json", j('{"version": 1, "private_key": "-----BEGIN OPENSSH PRIVATE KEY-----\\nAAA\\n'
                         '-----END OPENSSH PRIVATE KEY-----"}')),
    # netdrives.json with "version" (the lists above: the form before it)
    ("netdrives.json", j('{"version": 1, "services": [{"name": "S", "drives": [{"name": "a", "url": "smb://h/{user}$"}]}]}')),
    ("netdrives.json", j('{"version": 1, "services": []}')),
    ("netdrives.json", j('{"version": 1, "services": [{"name": "S", "drives": [{"name": "a", "url": "smb://h/{user}$", "personal": true},'
                         ' {"name": "b", "url": "smb://h/b", "personal": false}]}]}')),
    ("netdrives.json", j('{"version": 1, "services": [{"name": "S", "drives": [{"name": "a", "url": "smb://h/a", "personal": true}]},'
                         ' {"name": "T", "drives": [{"name": "b", "url": "davs://c/b", "personal": true}, {"name": "c", "url": "davs://c/c", "personal": "yes"}]}]}')),
    ("netdrives.json", j('{"version": 1, "services": {}, "drives": []}')),
    ("netdrives.json", j('{"version": 2}')),
    ("netdrives.json", j('{"services": [5, {"name": "A"}, {"name": "A", "domain": "-bad", "drives": [{"name": "b", "url": "ftp://x"}]}]}')),
    # Syntax, encoding and lines
    ("rooms.json", j('{\n  "version": 1,\n  "rooms": [\n    {"name": "a"},\n  ]\n}\n')),
    ("rooms.json", j('{\n  "version": 1,\n  "rooms": [],\n}\n')),
    ("device.json", j('{\n  "version": 1\n  "room": "a"\n}\n')),
    ("device.json", j('{\n  "version" 1\n}\n')),
    ("device.json", j('{\n  "room": "a\n}\n')),
    ("device.json", j('{\n  "room": "a\tb"\n}\n')),
    ("device.json", j('{"room": "a\\qb"}')),
    ("device.json", j('{"room": "\\u12"}')),
    ("device.json", j('{"room": "\\ud800\\u12x4"}')),
    ("device.json", j('{"room": "\\ud800\\udc00", "number": "\\ud800x"}')),
    ("device.json", j('{"version": 1}}')),
    ("device.json", j('{"version": 1} // comment')),
    ("device.json", j('')),
    ("device.json", j(' \r\n\t ')),
    ("device.json", j('{')),
    ("device.json", j('[')),
    ("device.json", j('{,}')),
    ("device.json", j('-')),
    ("device.json", j('01')),
    ("device.json", j('{"version": 1, "room": \'a\'}')),
    ("device.json", j('{"version": 1, "room": "\u00e4\u00e4", "number": x}')),
    ("device.json", j('{"version": 1, "room": "\U0001f600", "number": x}')),
    ("device.json", b'\xef\xbb\xbf{"version": 1, "room": "r1", "number": "1"}'),
    ("device.json", b'\xef\xbb\xbf\xef\xbb\xbf{"version": 1}'),
    ("device.json", '{"version": 1, "room": "r\u00e41", "number": "1"}'.encode("utf-16")),
    ("device.json", b"\xfe\xff" + '{"version": 1,\r\n "room": x}'.encode("utf-16-be")),
    ("device.json", b"\xff\xfe" + '{\n"version": 1,\n"room": "\U0001f600"}'.encode("utf-16-le")),
    ("device.json", b"\xff\xfe" + '{\n"version": 1'.encode("utf-16-le") + b"\x00\xdc}\x00"),
    ("device.json", b"\xff\xfe" + '{\n\n"a": 1'.encode("utf-16-le") + b"\x00\xd8 \x00"),
    ("device.json", b"\xff\xfe" + '{"version": 1}'.encode("utf-16-le") + b"\x00"),
    ("device.json", b"\xff\xfe" + '{"version": 1}'.encode("utf-16-le") + b"\x00\xd8"),
    ("device.json", '{"version": 1}'.encode("utf-16-be")),
    ("device.json", '{"version": 1}'.encode("utf-32")),
    ("device.json", b'{"version": 1, "room": "a\x00"}'),
    ("device.json", b'{\n"room": "\xe4"\n}'),
    ("device.json", b'\xef\xbb\xbf{\n"room": "\xff"\n}'),
    ("device.json", b'{\n\n"room": "\xe2\x82"}'),
    ("device.json", b'{"room": "\xed\xa0\x80"}'),
    ("device.json", b'{"room": "\xf4\x90\x80\x80"}'),
    ("device.json", b'{"room": "\xc0\xaf"}'),
    ("device.json", b'{"room": "x"}\xe2'),
    ("device.json", b'{\r\n  "version": 1,\r\n  "room": "a b",\r\n  "number": "1"\r\n}\r\n'),
    ("device.json", b'{\r\n  "version": 1,\r\n  "room": "a",\r\n  "number": 1,\r\n}\r\n'),
    ("device.json", j('{"version": 1, "room": {"x": [1, 2]}, "room": "a", "number": "1"}')),
    ("device.json", j('{"version": 1, "number": "1", "room": {"x": "y"}, "room": 5}')),
    ("netdrives.json", j('[\n  {"name": "S",\n   "drives": [{"name": "a",\n "url": "smb://h/a b"}]}\n]')),
]


# Keys for classroom.json, made with ssh-keygen: whole, with a passphrase,
# of another type, cut off and changed. Never a real key.
def ssh_keygen(*args):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "key")
        subprocess.run(["ssh-keygen", "-q", "-C", "test", "-f", path, *args], check=True,
                       stdin=subprocess.DEVNULL)
        with open(path, encoding="ascii") as f:
            return f.read()


def classroom(key):
    return j(json.dumps({"version": 1, "private_key": key}, indent=2))


if not shutil.which("ssh-keygen"):
    sys.exit("check-config-editor: ssh-keygen is not installed.")
KEY = ssh_keygen("-t", "ed25519", "-N", "")
KEY_LINES = KEY.strip().split("\n")
KEY_DATA = base64.b64decode("".join(KEY_LINES[1:-1]))


def armored(data):
    body = base64.b64encode(data).decode()
    return "\n".join([KEY_LINES[0]] + [body[i:i + 70] for i in range(0, len(body), 70)] + [KEY_LINES[-1]]) + "\n"


CASES += [
    ("classroom.json", classroom(KEY)),
    ("classroom.json", classroom(KEY.replace("\n", "\r\n"))),
    ("classroom.json", classroom("  " + KEY.replace("\n", " \n "))),
    ("classroom.json", classroom(ssh_keygen("-t", "ed25519", "-N", "a passphrase"))),
    ("classroom.json", classroom(ssh_keygen("-t", "ecdsa", "-N", ""))),
    ("classroom.json", classroom(armored(KEY_DATA[:-20]))),
    ("classroom.json", classroom(armored(KEY_DATA[:60]))),
    ("classroom.json", classroom(armored(KEY_DATA + b"\0" * 3))),
    ("classroom.json", classroom(armored(b"openssh-key-v2\0" + KEY_DATA[15:]))),
    ("classroom.json", classroom(armored(KEY_DATA[:-90] + bytes([KEY_DATA[-90] ^ 1]) + KEY_DATA[-89:]))),
    ("classroom.json", classroom(armored(KEY_DATA[:-150] + bytes([KEY_DATA[-150] ^ 1]) + KEY_DATA[-149:]))),
]

FIRST_EXAMPLE = len(CASES)
for name in sorted(os.listdir(EXAMPLES)):
    if name.endswith(".json"):
        with open(os.path.join(EXAMPLES, name), "rb") as f:
            CASES.append((name, f.read()))
EXAMPLE_NAMES = {name for name in os.listdir(EXAMPLES) if name.endswith(".json")}


def topic_of(name):
    return re.match(r"([a-z]+)", name.lower()).group(1)


def python_problems(topic, name, raw):
    """(problems, data or None) of the installer's checks."""
    try:
        doc = gc.parse(name, raw)
    except gc.ConfigError as error:
        return error.problems, None
    return gc.check_document(topic, doc), doc.data


def plain(problem_list):
    return [[p.file, p.line, p.english, p.german] for p in problem_list]


def canonical(value):
    """The data with key order and number types, for an exact comparison."""
    if isinstance(value, bool):
        return ["bool", value]
    if isinstance(value, int):
        return ["int", value]
    if isinstance(value, float):
        return ["float", repr(value)]
    if isinstance(value, list):
        return ["list", [canonical(v) for v in value]]
    if isinstance(value, dict):
        return ["dict", [[k, canonical(v)] for k, v in value.items()]]
    return [type(value).__name__, value]


HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const [coreFile, casesFile, urisFile, drivesFile] = process.argv.slice(2);
const context = { TextEncoder, TextDecoder, Uint8Array, DataView, Promise };
vm.createContext(context);
vm.runInContext(fs.readFileSync(coreFile, "utf8") + "\nthis.GoldfishCore = GoldfishCore;", context);
const C = context.GoldfishCore;
const plain = (list) => list.map((p) => [p.file, p.line, p.en, p.de]);
const cases = JSON.parse(fs.readFileSync(casesFile, "utf8"));
const out = cases.map(([name, b64]) => {
  const bytes = new Uint8Array(Buffer.from(b64, "base64"));
  const topic = C.topicOf(name);
  const result = C.checkFile(topic, name, bytes);
  const entry = { topic, problems: plain(result.problems), written: null };
  if (result.data !== null) {
    entry.written = C.dumps(C.upgrade(topic, result.data));
    entry.writtenProblems = plain(C.checkData(topic, C.upgrade(topic, result.data)));
  }
  return entry;
});
const files = cases.slice(0, 3).map(([name, b64], i) => ({ name: i + "-" + name, data: new Uint8Array(Buffer.from(b64, "base64")) }));
const zipped = C.zip(files, new Date(2026, 11, 17, 10, 30, 0));
const back = C.unzipEntries(zipped).map((e) => [e.name, e.method, Buffer.from(e.data).toString("base64")]);
const uris = JSON.parse(fs.readFileSync(urisFile, "utf8")).map((value) => C.printerUri(value));
const drives = JSON.parse(fs.readFileSync(drivesFile, "utf8")).map((value) => C.netdriveUrl(value));
(async () => {
  const keys = [];
  for (let i = 0; i < 3; i++) {
    const key = await C.generateSchoolKey(globalThis.crypto);
    keys.push([key, await C.schoolKeyFingerprint(globalThis.crypto, key)]);
  }
  const pairing = [0, 1, 2].map(() => C.generatePairingKey(globalThis.crypto));
  process.stdout.write(JSON.stringify({ out, zip: Buffer.from(zipped).toString("base64"), back, uris, drives, keys, pairing }));
})().catch((error) => { console.error(error); process.exit(1); });
"""

# The printer address field: what a person types, and what the page writes
# to rooms.json (None: kept as typed, and the checks refuse it). Every
# address the page builds must pass the installer's check.
PRINTER_URIS = [
    ("hp-lehrerzimmer", "ipp://hp-lehrerzimmer.local/ipp/print"),
    ("  HP-Lehrerzimmer ", "ipp://HP-Lehrerzimmer.local/ipp/print"),
    ("hp-lehrerzimmer.local", "ipp://hp-lehrerzimmer.local/ipp/print"),
    ("192.168.10.25", "ipp://192.168.10.25/ipp/print"),
    ("192.168.10.25:631", "ipp://192.168.10.25:631/ipp/print"),
    ("drucker-lz.schule.example", "ipp://drucker-lz.schule.example/ipp/print"),
    ("drucker-lz.schule.example.", "ipp://drucker-lz.schule.example/ipp/print"),
    ("fd00::25", "ipp://[fd00::25]/ipp/print"),
    ("[fd00::25]:631", "ipp://[fd00::25]:631/ipp/print"),
    ("ipp://192.168.10.25/ipp/print", "ipp://192.168.10.25/ipp/print"),
    ("ipps://drucker.schule.example/printers/lz", "ipps://drucker.schule.example/printers/lz"),
    ("http://192.168.10.25", None),
    ("HP LaserJet", None),
    ("2041", None),
    ("", None),
]

# The address field of a network drive: what a person types; the page
# writes it with the server's name in lower case, as the installer reads a
# package (goldfish_config.netdrive_url_lower_host).
NETDRIVE_URLS = [
    "smb://Schulserver/{user}$",
    "smb://SRV.Schule.Example:445/Home$/{user}",
    "davs://Cloud.Example.ORG/remote.php/dav/files/{user}/",
    "dav://SchulServer:8088/Dav/{user}/",
    "davs://www.lernsax.de/webdav.php",
    "smb://[FD00::25]/Tausch",
    "SMB://Server",
    "smb:",
    "",
]

node = shutil.which("node")
if not node:
    sys.exit("check-config-editor: node is not installed.")
with tempfile.TemporaryDirectory() as tmp:
    with open(os.path.join(tmp, "core.js"), "w", encoding="utf-8") as f:
        f.write(core)
    with open(os.path.join(tmp, "harness.js"), "w", encoding="utf-8") as f:
        f.write(HARNESS)
    with open(os.path.join(tmp, "cases.json"), "w", encoding="utf-8") as f:
        json.dump([[name, base64.b64encode(raw).decode()] for name, raw in CASES], f)
    with open(os.path.join(tmp, "uris.json"), "w", encoding="utf-8") as f:
        json.dump([typed for typed, _ in PRINTER_URIS], f)
    with open(os.path.join(tmp, "drives.json"), "w", encoding="utf-8") as f:
        json.dump(NETDRIVE_URLS, f)
    run = subprocess.run([node, os.path.join(tmp, "harness.js"), os.path.join(tmp, "core.js"),
                          os.path.join(tmp, "cases.json"), os.path.join(tmp, "uris.json"),
                          os.path.join(tmp, "drives.json")],
                         capture_output=True, text=True)
    if run.returncode:
        sys.exit("check-config-editor: the page's script failed in node:\n" + run.stderr)
    result = json.loads(run.stdout)

for index, ((name, raw), js) in enumerate(zip(CASES, result["out"])):
    topic = topic_of(name)
    label = f"{name} {raw[:60]!r}"
    if js["topic"] != topic:
        problems.append(f"{label}: the page takes it for {js['topic']}, not {topic}")
        continue
    expected, data = python_problems(topic, name, raw)
    if js["problems"] != plain(expected):
        problems.append(f"{label}:\n  python: {plain(expected)}\n  page:   {js['problems']}")
    if (data is None) != (js["written"] is None):
        problems.append(f"{label}: python {'could not' if data is None else 'could'} read it, the page "
                        f"{'could not' if js['written'] is None else 'could'}")
        continue
    if data is None:
        continue
    written = js["written"].encode()
    again, data_again = python_problems(topic, f"{topic}.json", written)
    original = json.loads(gc.decode(name, raw).replace("\r\n", "\n"), object_pairs_hook=dict)
    if topic == "netdrives" and isinstance(original, list):
        # The form before "version" 1 is written in today's form.
        original = {"version": 1, "services": original}
    if data_again is None or canonical(json.loads(written, object_pairs_hook=dict)) != canonical(original):
        problems.append(f"{label}: the file the page writes holds other data:\n{js['written']}")
    if plain(again) != js["writtenProblems"]:
        problems.append(f"{label}: the file the page writes:\n  python: {plain(again)}\n"
                        f"  page:   {js['writtenProblems']}\n{js['written']}")
    if index >= FIRST_EXAMPLE and written != raw:
        problems.append(f"the example {name} is not written back unchanged by the page:\n{js['written']}")

zipped = base64.b64decode(result["zip"])
with tempfile.TemporaryDirectory() as tmp:
    import zipfile
    path = os.path.join(tmp, "a.zip")
    with open(path, "wb") as f:
        f.write(zipped)
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            problems.append("the ZIP of the page is damaged")
        for i, (name, raw) in enumerate(CASES[:3]):
            if z.read(f"{i}-{name}") != raw:
                problems.append(f"the ZIP of the page changes {name}")
if [[n, m, base64.b64decode(d)] for n, m, d in result["back"]] != [[f"{i}-{n}", 0, r] for i, (n, r) in enumerate(CASES[:3])]:
    problems.append("the page does not read its own ZIP back")

# The school keys the page generates.
for key, fingerprint in result["keys"]:
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "key")
        with open(os.path.join(tmp, "key"), "w", encoding="ascii") as f:
            f.write(key)
        os.chmod(path, 0o600)
        derived = subprocess.run(["ssh-keygen", "-y", "-f", path], capture_output=True, text=True)
        listed = subprocess.run(["ssh-keygen", "-l", "-f", path], capture_output=True, text=True)
    expected, _ = python_problems("classroom", "classroom.json", classroom(key))
    if derived.returncode or listed.returncode:
        problems.append(f"ssh-keygen cannot read a key the page generates: {derived.stderr}{listed.stderr}\n{key}")
    elif derived.stdout.split()[:2] != gc.school_public_key(key).split()[:2]:
        problems.append(f"a key the page generates has another public key for ssh-keygen:\n{key}")
    elif listed.stdout.split()[1] != fingerprint or fingerprint != gc.school_key_fingerprint(key):
        problems.append(f"the page shows the fingerprint {fingerprint}, ssh-keygen {listed.stdout.split()[1]}")
    if expected:
        problems.append(f"the checks refuse a key the page generates: {plain(expected)}")

# The pairing keys of server.json the page generates: 32 random bytes each.
pairing = result["pairing"]
if len(set(pairing)) != len(pairing):
    problems.append(f"the page generates the same pairing key twice: {pairing}")
for key in pairing:
    expected, _ = python_problems("server", "server.json", j(json.dumps({"version": 1, "key": key})))
    if len(base64.b64decode(key)) != 32 or expected:
        problems.append(f"the checks refuse a pairing key the page generates: {key} {plain(expected) if expected else ''}")

def uri_problems(uri):
    rooms = {"version": 1, "printers": [{"name": "P", "uri": uri}]}
    try:
        gc.check_data("rooms", rooms)
    except gc.ConfigError as error:
        return error.text()
    return None


for (typed, expected), got in zip(PRINTER_URIS, result["uris"]):
    want = typed if expected is None else expected
    if got != want:
        problems.append(f"printer address {typed!r}: the page writes {got!r}, expected {want!r}")
    elif expected is not None and uri_problems(got):
        problems.append(f"printer address {typed!r}: the installer refuses {got!r}: {uri_problems(got)}")
    elif expected is None and typed.strip() and not uri_problems(got):
        problems.append(f"printer address {typed!r}: kept as typed, but the installer accepts it")

for typed, got in zip(NETDRIVE_URLS, result["drives"]):
    want = gc.netdrive_url_lower_host(typed)
    if got != want:
        problems.append(f"network drive address {typed!r}: the page writes {got!r}, the installer reads {want!r}")

if problems:
    print("The configuration editor (installer/stick/config-editor.html) and the installer's checks disagree:\n")
    for p in problems:
        print("-", p)
    sys.exit(1)
print(f"Configuration editor: {len(CASES)} files checked the same as the installer, "
      f"{len(EXAMPLE_NAMES)} examples written back unchanged, {len(PRINTER_URIS)} printer addresses built, "
      f"{len(NETDRIVE_URLS)} network drive addresses written with the server in lower case "
      f"as expected, {len(result['keys'])} generated school keys read by ssh-keygen, "
      "ZIP and Content-Security-Policy fine.")
