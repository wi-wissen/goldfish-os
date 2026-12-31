#!/usr/bin/python3
"""Checks that the documentation of the configuration package matches the
example files.

The example files in installer/stick/examples/ are the one source of truth.
The README section "The configuration package" and the website's page of
each file (site/config/<file>/ and site/de/config/<file>/, written by
build/site-docs.py) each carry a copy of every example and a list of every
key. This check fails when

- a page written by build/site-docs.py is not up to date;
- the default app list on the page of apps.json is not exactly the list in
  config/flatpaks.list, or does not pass the installer's checks;
- the smallest example on a file's page does not pass the installer's checks
  (with a key made for the check in place of the school key's placeholder);

- an example block in the README or on a site page differs from its file,
  or an example file has no block;
- the README and the two site pages do not document the same keys, file by
  file, or a key that an example uses is not documented;
- an example file does not pass the installer's checks (the placeholders
  aside, which the checks refuse on purpose: the passwords
  "change-me" and the keys "generate-me" of classroom.json and server.json);
- the example netdrives.json does not pass the check of "My files"
  (netdrives/goldfish-netdrives --check), which reads that file on the
  device (skipped if a school left netdrives/ out).

Run from anywhere: python3 build/check-config-docs.py
"""

import html
import json
import os
import re
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(REPO, "installer/stick/examples")
README = os.path.join(REPO, "README.md")
APP_LIST = os.path.join(REPO, "config/flatpaks.list")
TOPICS = ["device", "network", "admin", "apps", "desktop", "rooms", "netdrives", "classroom", "server"]
SITE_LANGUAGES = {"site/config": "English", "site/de/config": "German"}

sys.path.insert(0, os.path.join(REPO, "system/usr/lib/goldfish"))
import goldfish_config  # noqa: E402

# The pairing key of server.json in place of its placeholder: 32 zero bytes.
THROWAWAY_PAIRING_KEY = "A" * 43 + "="
problems = []


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def normalise(text):
    return "\n".join(line.rstrip() for line in text.strip("\n").splitlines())


def used_keys(data, prefix=""):
    """Key paths an example uses, written as in the docs: wifi.ssid,
    printers[].name, [].drives[].url. "version" is described once for all
    files; "bookmarks" is documented as a whole."""
    if isinstance(data, list):
        if not any(isinstance(item, (dict, list)) for item in data):
            return {prefix} if prefix else set()
        return set().union(*(used_keys(item, prefix + "[]") for item in data))
    if not isinstance(data, dict):
        return {prefix}
    keys = set()
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if path == "version":
            continue
        if path == "bookmarks":
            keys.add(path)
        else:
            keys |= used_keys(value, path)
    return keys


def throwaway_key():
    """An Ed25519 key made for this check only, in place of the placeholder."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "key")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "example", "-f", path],
                       check=True, stdin=subprocess.DEVNULL)
        return read(path)


examples = {}
for name in sorted(os.listdir(EXAMPLES)):
    if name.endswith(".json"):
        examples[name] = read(os.path.join(EXAMPLES, name))

# --- README ----------------------------------------------------------------------------
readme = read(README)
section = re.search(r"^## The configuration package\n(.*?)^## ", readme, re.S | re.M)
if not section:
    sys.exit("README.md has no section \"## The configuration package\".")
readme_examples = dict(re.findall(r"<!-- example: (\S+) -->\n```json\n(.*?)```", section.group(1), re.S))
readme_keys = {}
for part in re.split(r"^### ", section.group(1), flags=re.M)[1:]:
    title = part.split("\n", 1)[0].strip()
    readme_keys[title] = set(re.findall(r"^\| `([^`]+)` \|", part, re.M))

# --- Site pages ------------------------------------------------------------------------
default_apps = [line.split("#", 1)[0].strip() for line in read(APP_LIST).splitlines()]
default_apps = [entry for entry in default_apps if entry]
generated = subprocess.run([sys.executable, "-B", os.path.join(REPO, "build/site-docs.py"), "--check"],
                           capture_output=True, text=True)
if generated.returncode:
    problems.append((generated.stdout + generated.stderr).strip())
site = {}
for folder in SITE_LANGUAGES:
    blocks, keys = {}, {}
    for topic in TOPICS:
        page = os.path.join(REPO, folder, topic, "index.html")
        if not os.path.exists(page):
            problems.append(f"{folder}/{topic}/: the page is missing.")
            continue
        text = read(page)
        blocks.update({name: html.unescape(body) for name, body in
                       re.findall(r'<pre class="code" data-example="([^"]+)">(.*?)</pre>', text, re.S)})
        for name, body in re.findall(r'<dl class="keys" data-file="([^"]+)">(.*?)</dl>', text, re.S):
            keys[name] = {html.unescape(k) for k in re.findall(r"<dt><code>([^<]+)</code>", body)}
        for name, body in re.findall(r'<pre class="code" data-minimal="([^"]+)">(.*?)</pre>', text, re.S):
            minimal = json.loads(html.unescape(body))
            if name == "classroom.json":
                # The placeholder of the school key, as in the example.
                minimal = dict(minimal, private_key=throwaway_key())
            if name == "server.json":
                minimal = dict(minimal, key=THROWAWAY_PAIRING_KEY)
            try:
                goldfish_config.check_data(name[:-len(".json")], minimal)
            except goldfish_config.ConfigError as error:
                problems.append(f"{folder}/{topic}/: the smallest example is refused: {error.text()}")
        for name, body in re.findall(r'<pre class="code" data-default="([^"]+)">(.*?)</pre>', text, re.S):
            shown = json.loads(html.unescape(body))
            if shown.get("apps") != default_apps:
                problems.append(f"{folder}/{topic}/: the default app list differs from config/flatpaks.list.")
            try:
                goldfish_config.check_data(name[:-len(".json")], shown)
            except goldfish_config.ConfigError as error:
                problems.append(f"{folder}/{topic}/: the default app list is refused: {error.text()}")
        if topic == "apps" and 'data-default="apps.json"' not in text:
            problems.append(f"{folder}/{topic}/: the default app list is missing.")
    site[folder + "/<file>/"] = (blocks, keys)

# --- Compare ---------------------------------------------------------------------------
sources = {"README.md": (readme_examples, readme_keys)}
sources.update(site)
for name, content in examples.items():
    for source, (blocks, keys) in sources.items():
        if name not in blocks:
            problems.append(f"{source}: no example block for {name}.")
        elif normalise(blocks[name]) != normalise(content):
            problems.append(f"{source}: the example of {name} differs from installer/stick/examples/{name}.")
        if name not in keys:
            problems.append(f"{source}: no key list for {name}.")
    documented = readme_keys.get(name, set())
    for source, (_, keys) in site.items():
        if keys.get(name, set()) != documented:
            problems.append(f"{source}: the keys of {name} differ from the README: "
                            f"{sorted(keys.get(name, set()) ^ documented)}.")
    data = json.loads(content)
    missing = used_keys(data) - documented
    if missing:
        problems.append(f"README.md: {name} uses keys that are not documented: {sorted(missing)}.")
    for source, (blocks, keys) in sources.items():
        for extra in set(blocks) - set(examples):
            problems.append(f"{source}: example block {extra} has no file in installer/stick/examples/.")

    topic = name[:-len(".json")]
    if topic == "admin":
        data = dict(data, password="example-password", root_password="example-main-password")
    if topic == "desktop":
        data = dict(data)
        data.pop("wallpaper", None)
    if topic == "classroom":
        data = dict(data, private_key=throwaway_key())
    if topic == "server":
        data = dict(data, key=THROWAWAY_PAIRING_KEY)
    try:
        goldfish_config.check_data(topic, data)
    except goldfish_config.ConfigError as error:
        problems.append(f"installer/stick/examples/{name}: {error.text()}")

netdrives_tool = os.path.join(REPO, "netdrives/goldfish-netdrives")
if os.path.exists(netdrives_tool):
    result = subprocess.run([sys.executable, "-I", netdrives_tool, "--check", os.path.join(EXAMPLES, "netdrives.json")],
                            capture_output=True, text=True)
    if result.returncode != 0:
        problems.append("installer/stick/examples/netdrives.json: goldfish-netdrives --check refuses it: "
                        + (result.stdout + result.stderr).strip())

if problems:
    print("The documentation of the configuration package does not match the examples:", file=sys.stderr)
    for p in dict.fromkeys(problems):
        print(f"- {p}", file=sys.stderr)
    sys.exit(1)
print(f"The README and the site pages ({', '.join(SITE_LANGUAGES.values())}) document "
      f"{len(examples)} example files consistently.")
