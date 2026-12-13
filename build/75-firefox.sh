#!/usr/bin/env bash
# Firefox (SPEC "Firefox"): the policies and the profile of the shared account.
#
# Policies: config/firefox/policies.json is installed as
# /usr/share/goldfish/firefox/policies.json. goldfish-firefox-policy.service
# adds the device's bookmarks at every boot and writes the result to
# /etc/firefox/policies/policies.json, the file Firefox reads.
#
# Profile: the extensions are installed into the profile here, at build time,
# by starting Firefox once without a window with the same policies. The
# finished profile becomes part of the home template, so on the device
# Firefox starts with uBlock Origin and Unhook already installed and set up,
# offline too. (Installed at every boot instead, Unhook would open its welcome
# page each time, and uBlock Origin would download its filter lists again.)
# Then the settings from config/firefox/extension-settings.json are written
# into the extensions' storage: for each extension ID, the keys and values of
# its storage.sync area, where Unhook keeps its switches. The build fails if
# a key is not one the extension itself uses, so a renamed setting is
# noticed. It also fails if a filter list named in the policy is unknown to
# uBlock Origin, or if the regional list of a language in LANGUAGES is not
# enabled.
#
# The profile is made for the shared account's home, /var/home/schule; its
# files name that path.
set -euo pipefail

policy_source=/ctx/config/firefox/policies.json
settings_source=/ctx/config/firefox/extension-settings.json
template=/usr/share/goldfish/home-template
home=/var/home/schule

python3 -c 'import json, sys; [json.load(open(f)) for f in sys.argv[1:]]' "$policy_source" "$settings_source" ||
    { echo "config/firefox/: a file is not valid JSON." >&2; exit 1; }
install -D -m 0644 "$policy_source" /usr/share/goldfish/firefox/policies.json

# Firefox's language packs for LANGUAGES, installed into the profile by the
# same policy, from Fedora's files in the image (no download). Firefox then
# shows its menus in the language of the session. (Fedora's start script
# offers the language pack only as a sideloaded extension, which a profile
# made in advance does not pick up.) English is built in.
python3 - /usr/share/goldfish/firefox/policies.json "$(bash /ctx/system/usr/libexec/goldfish/env-value /ctx/config/school.env LANGUAGES)" <<'PY'
import json, os, sys, zipfile
policy_file = sys.argv[1]
languages = [lang.strip() for lang in sys.argv[2].split(",") if lang.strip()]
policy = json.load(open(policy_file))
settings = policy["policies"].setdefault("ExtensionSettings", {})
for lang in languages:
    if lang.split("_")[0] == "en":
        continue
    tag = lang.replace("_", "-")
    for name in (tag, tag.split("-")[0]):
        path = f"/usr/lib64/firefox/langpacks/langpack-{name}@firefox.mozilla.org.xpi"
        if os.path.exists(path):
            break
    else:
        sys.exit(f"config/school.env: Firefox has no language pack for '{lang}' in LANGUAGES.")
    # Fedora's short names are links to a regional pack (pt -> pt-PT); the
    # policy needs the ID that the pack itself carries.
    path = os.path.realpath(path)
    with zipfile.ZipFile(path) as xpi:
        manifest = json.load(xpi.open("manifest.json"))
    addon_id = (manifest.get("browser_specific_settings") or manifest["applications"])["gecko"]["id"]
    settings[addon_id] = {"installation_mode": "force_installed", "install_url": f"file://{path}"}
    print(f"Firefox language pack for {lang}: {addon_id}")
json.dump(policy, open(policy_file, "w"), indent=2)
PY

# The policy file as a device without bookmarks gets it, written by the same
# code as on the device; removed again at the end (the device writes its own).
etc_firefox_existed=false
[ -d /etc/firefox ] && etc_firefox_existed=true
/usr/libexec/goldfish/goldfish-apply-setup --firefox-policy-only

var_home_existed=false
[ -d /var/home ] && var_home_existed=true
rm -rf "$home"
install -d -m 0700 "$home"

echo "Starting Firefox once to set up the profile"
# Without a window. Firefox's process sandboxes need kernel features that a
# container build does not offer; they are off for this one run only.
HOME=$home LANG=C.UTF-8 MOZ_HEADLESS=1 \
    MOZ_DISABLE_CONTENT_SANDBOX=1 MOZ_DISABLE_GMP_SANDBOX=1 MOZ_DISABLE_RDD_SANDBOX=1 \
    MOZ_DISABLE_SOCKET_PROCESS_SANDBOX=1 MOZ_DISABLE_UTILITY_SANDBOX=1 \
    MOZ_CRASHREPORTER_DISABLE=1 \
    firefox --headless --marionette --no-remote about:blank > /tmp/firefox-build.log 2>&1 &
firefox_pid=$!

python3 - "$home" /usr/share/goldfish/firefox/policies.json "$settings_source" "$firefox_pid" <<'PY' || { cat /tmp/firefox-build.log >&2; kill "$firefox_pid" 2> /dev/null || true; exit 1; }
"""Waits until Firefox has installed the extensions and they have stored
their settings, then quits Firefox cleanly through its remote protocol
(Marionette), so that the profile is complete on disk."""
import configparser
import glob
import json
import os
import socket
import sqlite3
import sys
import time

home, policy_file, settings_file, pid = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
policy = json.load(open(policy_file))["policies"]
forced = [i for i, s in policy.get("ExtensionSettings", {}).items()
          if s.get("installation_mode") == "force_installed"]
with_settings = list(json.load(open(settings_file)))


def alive():
    try:
        os.kill(pid, 0)
        return os.path.exists(f"/proc/{pid}") and open(f"/proc/{pid}/stat").read().split()[2] != "Z"
    except OSError:
        return False


def profile_dir():
    for path in glob.glob(f"{home}/.config/mozilla/firefox/*/extensions.json") + \
            glob.glob(f"{home}/.mozilla/firefox/*/extensions.json"):
        return os.path.dirname(path)
    return None


def ready():
    profile = profile_dir()
    if not profile:
        return False
    try:
        addons = json.load(open(f"{profile}/extensions.json"))["addons"]
    except (OSError, ValueError, KeyError):
        return False
    active = {a["id"] for a in addons if a.get("active")}
    if not set(forced) <= active:
        return False
    try:
        db = sqlite3.connect(f"file:{profile}/storage-sync-v2.sqlite?mode=ro", uri=True)
        stored = {row[0] for row in db.execute("SELECT ext_id FROM storage_sync_data WHERE data IS NOT NULL")}
        db.close()
    except sqlite3.Error:
        return False
    return set(with_settings) <= stored


deadline = time.time() + 600
while not ready():
    if not alive():
        sys.exit("Firefox ended before the extensions were installed.")
    if time.time() > deadline:
        sys.exit(f"The extensions {forced} were not installed within 10 minutes.")
    time.sleep(2)
print(f"Extensions installed: {', '.join(forced)}")
# Give uBlock Origin time to download and compile its filter lists.
time.sleep(60)


def marionette_quit():
    sock = socket.create_connection(("127.0.0.1", 2828), timeout=60)
    stream = sock.makefile("rb")

    def receive():
        length = b""
        while (char := stream.read(1)) != b":":
            if not char:
                raise EOFError("Marionette closed the connection")
            length += char
        return json.loads(stream.read(int(length)))

    def command(number, name, parameters):
        data = json.dumps([0, number, name, parameters]).encode()
        sock.sendall(str(len(data)).encode() + b":" + data)
        reply = receive()
        if reply[2]:
            raise RuntimeError(f"{name}: {reply[2]}")
        return reply[3]

    receive()  # greeting
    command(1, "WebDriver:NewSession", {"capabilities": {}})
    command(2, "Marionette:Quit", {"flags": ["eAttemptQuit"]})


marionette_quit()
deadline = time.time() + 120
while alive():
    if time.time() > deadline:
        sys.exit("Firefox did not quit within 2 minutes.")
    time.sleep(1)
print("Firefox quit.")
PY
wait "$firefox_pid" || true

# The profile Firefox chose for this installation (installs.ini).
firefox_dir=$(dirname "$(find "$home" -name installs.ini -path '*firefox*' | head -n 1)")
profile=$firefox_dir/$(sed -n 's/^Default=//p' "$firefox_dir/installs.ini" | head -n 1)
[ -f "$profile/extensions.json" ] || { echo "No Firefox profile in ${firefox_dir}." >&2; exit 1; }
echo "Profile: ${profile}"

python3 - "$profile" "$settings_source" /usr/share/goldfish/firefox/policies.json /ctx/config/school.env <<'PY'
"""Writes the extension settings and checks the filter lists of uBlock Origin."""
import json
import sqlite3
import subprocess
import sys
import zipfile

profile, settings_file, policy_file, school_env = sys.argv[1:]
errors = []

# 1. Settings in storage.sync (Firefox keeps them as JSON in this database).
settings = json.load(open(settings_file))
db = sqlite3.connect(f"{profile}/storage-sync-v2.sqlite")
for ext_id, values in settings.items():
    row = db.execute("SELECT data FROM storage_sync_data WHERE ext_id = ?", (ext_id,)).fetchone()
    if row is None or row[0] is None:
        errors.append(f"{ext_id} stored no settings, so its setting names cannot be checked.")
        continue
    data = json.loads(row[0])
    for key, value in values.items():
        if key not in data:
            errors.append(f"config/firefox/extension-settings.json: {ext_id} has no setting '{key}' "
                          f"(its settings: {', '.join(sorted(data))}).")
        elif type(data[key]) is not type(value):
            errors.append(f"config/firefox/extension-settings.json: {ext_id} '{key}' must be "
                          f"{type(data[key]).__name__}, not {type(value).__name__}.")
        else:
            data[key] = value
    db.execute("UPDATE storage_sync_data SET data = ? WHERE ext_id = ?",
               (json.dumps(data, separators=(",", ":")), ext_id))
    print(f"{ext_id}: {len(values)} settings written")
db.commit()
db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
db.close()

# 2. uBlock Origin's filter lists, against the list catalogue in its package.
policy = json.load(open(policy_file))["policies"]
ubo = "uBlock0@raymondhill.net"
lists = (policy.get("3rdparty", {}).get("Extensions", {}).get(ubo, {})
         .get("toOverwrite", {}).get("filterLists"))
if lists is not None:
    with zipfile.ZipFile(f"{profile}/extensions/{ubo}.xpi") as xpi:
        catalogue = json.loads(xpi.read("assets/assets.json"))
    known = {token for token, entry in catalogue.items() if entry.get("content") == "filters"}
    for token in lists:
        if token != "user-filters" and token not in known and "://" not in token:
            errors.append(f"config/firefox/policies.json: uBlock Origin has no filter list '{token}'.")
    languages = subprocess.run(["bash", "/ctx/system/usr/libexec/goldfish/env-value", school_env, "LANGUAGES"],
                               capture_output=True, text=True, check=True).stdout.strip()
    for lang in {l.strip().split("_")[0] for l in languages.split(",") if l.strip()}:
        regional = sorted(token for token, entry in catalogue.items()
                          if entry.get("group") == "regions" and lang in entry.get("lang", "").split())
        missing = [token for token in regional if token not in lists]
        if missing:
            titles = ", ".join(f"{t} ({catalogue[t].get('title', '')})" for t in missing)
            errors.append(f"config/firefox/policies.json: LANGUAGES has '{lang}', but its regional "
                          f"filter list is not in uBlock Origin's filterLists: {titles}.")
        elif regional:
            print(f"uBlock Origin: regional filter list for '{lang}': {', '.join(regional)}")

# 3. The versions of the extensions in the template, for the build log.
for addon in json.load(open(f"{profile}/extensions.json"))["addons"]:
    if addon.get("location") == "app-profile":
        print(f"Extension in the template: {addon['id']} {addon['version']}")

if errors:
    sys.exit("\n".join(errors))
PY

# Files that only describe the build run (session, crash and telemetry data,
# lock files, caches). The rest is the profile as Firefox left it.
rm -rf "$home/.cache" \
    "$firefox_dir/Crash Reports" "$firefox_dir/Pending Pings" \
    "$profile/lock" "$profile/.parentlock" \
    "$profile/sessionstore.jsonlz4" "$profile/sessionstore-backups" "$profile/sessionCheckpoints.json" \
    "$profile/crashes" "$profile/minidumps" "$profile/datareporting" "$profile/saved-telemetry-pings" \
    "$profile/startupCache" "$profile/cache2" "$profile/thumbnails" "$profile/shader-cache" \
    "$profile/storage/temporary" "$profile/storage/to-be-removed" "$profile/Telemetry.ShutdownTime.txt"
find "$profile" \( -name '*-wal' -o -name '*-shm' \) -size 0 -delete

# Into the home template, at the same place below the home directory.
relative=${firefox_dir#"$home"/}
install -d -m 0755 "$template/$(dirname "$relative")"
rm -rf "${template:?}/${relative}"
cp -a "$firefox_dir" "$template/$relative"
chown -R root:root "$template/$relative"
du -sh "$template/$relative"

rm -rf "$home"
$var_home_existed || rmdir /var/home
rm -rf /etc/firefox/policies
$etc_firefox_existed || rmdir /etc/firefox
rm -f /tmp/firefox-build.log
