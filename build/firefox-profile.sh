#!/usr/bin/env bash
# Firefox (SPEC "Firefox"), first half: runs in the build stage
# "firefox-profile" of the Containerfile, not in the image. Firefox itself is
# the Flatpak org.mozilla.firefox from Flathub, installed on the devices by
# goldfish-apps like every other app; the image carries no Firefox.
#
# This stage makes what the image needs from Firefox, with the same Firefox
# build the devices will install:
#   /out/policies.json   the policies of the image (config/firefox/policies.json
#                        plus the language packs of LANGUAGES), installed as
#                        /usr/share/goldfish/firefox/policies.json
#   /out/home/...        the Firefox profile of the shared account, below its
#                        home directory, for the home template
#   /out/firefox.txt     version and Flathub commit of the Firefox used
#
# How: the Flatpak is downloaded from Flathub into a scratch installation and
# its files are put where they are inside the Flatpak sandbox (/app). Firefox
# is then started once without a window, directly (the Flatpak sandbox cannot
# run in a container build), with the environment that Flatpak gives it on a
# device: the same home directory and the same XDG directories below
# ~/.var/app/org.mozilla.firefox. Outside the sandbox it reads the policies
# from /etc/firefox/policies (inside, from /app/etc/firefox/policies, where
# the devices provide them through the extension point
# org.mozilla.firefox.systemconfig). It installs the
# extensions of the policy and the language packs, which the Flatpak carries
# in /app/lib/firefox/distribution/extensions (from org.mozilla.firefox.Locale).
#
# Then, as before: the settings from config/firefox/extension-settings.json
# are written into the extensions' storage.sync area (Unhook's switches); the
# build fails if a key is not one the extension uses, if a filter list named
# in the policy is unknown to uBlock Origin, or if the regional list of a
# language in LANGUAGES is not enabled.
#
# When Flathub later updates Firefox on a device, Firefox upgrades this
# profile at its next start as after any update: its language pack is
# replaced by the new one from the distribution directory (checked in the VM
# test by simulating an update).
set -euo pipefail

policy_source=/ctx/config/firefox/policies.json
settings_source=/ctx/config/firefox/extension-settings.json
flathub_repo=/ctx/system/usr/share/flatpak/remotes.d/flathub.flatpakrepo
home=/var/home/schule
app=org.mozilla.firefox
appdata=$home/.var/app/$app
out=/out

python3 -c 'import json, sys; [json.load(open(f)) for f in sys.argv[1:]]' "$policy_source" "$settings_source" ||
    { echo "config/firefox/: a file is not valid JSON." >&2; exit 1; }
languages=$(bash /ctx/system/usr/libexec/goldfish/env-value /ctx/config/school.env LANGUAGES)

retry() {
    local attempt
    for attempt in 1 2 3 4 5; do
        "$@" && return 0
        echo "Attempt ${attempt} failed: $*" >&2
        [ "$attempt" -lt 5 ] && sleep $((attempt * 10))
    done
    return 1
}

# --- The Flatpak, from Flathub -----------------------------------------------
# The languages as goldfish-apps sets them on the devices (Flatpak installs
# only these parts of org.mozilla.firefox.Locale).
flatpak_langs=$(tr -d '[:space:]' <<< "$languages" | tr ',' '\n' | sed 's/_.*//' | awk 'NF && !seen[$0]++' | paste -s -d ';')
export FLATPAK_USER_DIR=/tmp/flatpak
flatpak --user remote-add --if-not-exists flathub "$flathub_repo"
flatpak --user config --set languages "$flatpak_langs"
# Without the runtime: Firefox runs on the libraries of this stage (Fedora
# Silverblue carries everything Mozilla's Firefox build needs).
retry flatpak --user install --noninteractive -y --no-deps --no-related flathub \
    "app/${app}/x86_64/stable" "runtime/${app}.Locale/x86_64/stable"
app_files=$(flatpak --user info --show-location "$app")/files
locale_files=$(flatpak --user info --show-location "${app}.Locale")/files
commit=$(flatpak --user info --show-commit "$app")
rm -rf /app
cp -a "$app_files" /app
# Only the languages of LANGUAGES, as Flatpak installs the Locale part on
# the devices (an explicitly installed .Locale ref here has all of them).
install -d /app/share/runtime/langpack
for lang in ${flatpak_langs//;/ }; do
    [ -d "$locale_files/$lang" ] && cp -a "$locale_files/$lang" /app/share/runtime/langpack/
done
version=$(sed -n 's/^Version=//p' /app/lib/firefox/application.ini)
build_id=$(sed -n 's/^BuildID=//p' /app/lib/firefox/application.ini)
echo "Firefox ${version} (build ${build_id}), Flathub commit ${commit}"
install -d "$out"
printf 'version=%s\nbuild=%s\ncommit=%s\n' "$version" "$build_id" "$commit" > "$out/firefox.txt"

# --- Policies ------------------------------------------------------------------
# The language packs of LANGUAGES: the Flatpak installs them into the profile
# from its distribution directory, but "ExtensionSettings": {"*": blocked}
# would block them too; so each is allowed by name. English is built in.
python3 - "$policy_source" "$out/policies.json" "$languages" <<'PY'
import json, os, sys, zipfile
source, target, languages = sys.argv[1], sys.argv[2], sys.argv[3]
policy = json.load(open(source))
settings = policy["policies"].setdefault("ExtensionSettings", {})
distribution = "/app/lib/firefox/distribution/extensions"
for lang in (l.strip() for l in languages.split(",") if l.strip()):
    if lang.split("_")[0] == "en":
        continue
    tag = lang.replace("_", "-")
    for name in (tag, tag.split("-")[0]):
        path = f"{distribution}/langpack-{name}@firefox.mozilla.org.xpi"
        if os.path.exists(path):  # the link resolves: the pack is installed
            break
    else:
        sys.exit(f"config/school.env: the Firefox Flatpak has no language pack for '{lang}' in LANGUAGES.")
    with zipfile.ZipFile(path) as xpi:
        manifest = json.load(xpi.open("manifest.json"))
    addon_id = (manifest.get("browser_specific_settings") or manifest["applications"])["gecko"]["id"]
    settings[addon_id] = {"installation_mode": "allowed"}
    print(f"Firefox language pack for {lang}: {addon_id} (from the Flatpak's distribution directory)")
json.dump(policy, open(target, "w"), indent=2)
PY
# For this run: the policy as a device without bookmarks gets it (see
# write_firefox_policy in goldfish-apply-setup).
install -d /etc/firefox/policies
python3 - "$out/policies.json" /etc/firefox/policies/policies.json <<'PY'
import json, sys
policy = json.load(open(sys.argv[1]))
policy["policies"].pop("Bookmarks", None)
policy["policies"]["DisplayBookmarksToolbar"] = "never"
json.dump(policy, open(sys.argv[2], "w"), indent=2)
PY

# --- Profile ---------------------------------------------------------------------
rm -rf "$home"
install -d -m 0700 "$home"
install -d "$appdata/config" "$appdata/cache/tmp" "$appdata/data" "$appdata/.local/state" "$appdata/.mozilla"

# Without a window. Firefox's process sandboxes need kernel features that a
# container build does not offer; they are off for these runs only.
# /app/bin/firefox is the Flatpak's start script (it sets TMPDIR).
start_firefox() {
    HOME=$home LANG=C.UTF-8 MOZ_HEADLESS=1 \
        XDG_CONFIG_HOME=$appdata/config XDG_CACHE_HOME=$appdata/cache \
        XDG_DATA_HOME=$appdata/data XDG_STATE_HOME=$appdata/.local/state \
        MOZ_DISABLE_CONTENT_SANDBOX=1 MOZ_DISABLE_GMP_SANDBOX=1 MOZ_DISABLE_RDD_SANDBOX=1 \
        MOZ_DISABLE_SOCKET_PROCESS_SANDBOX=1 MOZ_DISABLE_UTILITY_SANDBOX=1 \
        MOZ_CRASHREPORTER_DISABLE=1 \
        /app/bin/firefox --headless --marionette --no-remote about:blank >> /tmp/firefox-build.log 2>&1 &
    firefox_pid=$!
}

# Quits Firefox cleanly through its remote protocol (Marionette), so that the
# profile is complete on disk, and waits for it to end.
cat > /tmp/firefox-quit.py <<'PY'
import json, socket, sys, time
pid = int(sys.argv[1])


def alive():
    try:
        return open(f"/proc/{pid}/stat").read().split()[2] != "Z"
    except OSError:
        return False


deadline = time.time() + 120
while True:
    try:
        sock = socket.create_connection(("127.0.0.1", 2828), timeout=60)
        break
    except OSError:
        if not alive() or time.time() > deadline:
            sys.exit("Firefox's remote protocol did not answer.")
        time.sleep(1)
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
deadline = time.time() + 120
while alive():
    if time.time() > deadline:
        sys.exit("Firefox did not quit within 2 minutes.")
    time.sleep(1)
print("Firefox quit.")
PY

echo "Starting Firefox once to set up the profile"
start_firefox

python3 - "$home" /etc/firefox/policies/policies.json "$settings_source" "$firefox_pid" "$languages" <<'PY' || { cat /tmp/firefox-build.log >&2; kill "$firefox_pid" 2> /dev/null || true; exit 1; }
"""Waits until Firefox has installed the extensions and language packs and
the extensions have stored their settings."""
import glob
import json
import os
import sqlite3
import sys
import time

home, policy_file, settings_file, pid, languages = sys.argv[1:6]
pid = int(pid)
policy = json.load(open(policy_file))["policies"]
wanted = [i for i, s in policy.get("ExtensionSettings", {}).items()
          if s.get("installation_mode") == "force_installed"
          or (i.startswith("langpack-") and s.get("installation_mode") == "allowed")]
with_settings = list(json.load(open(settings_file)))


def alive():
    try:
        return open(f"/proc/{pid}/stat").read().split()[2] != "Z"
    except OSError:
        return False


def profile_dir():
    for path in glob.glob(f"{home}/.var/app/org.mozilla.firefox/config/mozilla/firefox/*/extensions.json") + \
            glob.glob(f"{home}/.var/app/org.mozilla.firefox/.mozilla/firefox/*/extensions.json"):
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
    if not set(wanted) <= active:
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
        sys.exit(f"The extensions and language packs {wanted} were not installed within 10 minutes.")
    time.sleep(2)
print(f"Extensions and language packs installed: {', '.join(wanted)}")
# Give uBlock Origin time to download and compile its filter lists.
time.sleep(60)

PY
python3 /tmp/firefox-quit.py "$firefox_pid" || { cat /tmp/firefox-build.log >&2; exit 1; }
wait "$firefox_pid" || true

# The profile Firefox chose for this installation (installs.ini).
firefox_dir=$(dirname "$(find "$appdata" -name installs.ini -path '*firefox*' | head -n 1)")
profile=$firefox_dir/$(sed -n 's/^Default=//p' "$firefox_dir/installs.ini" | head -n 1)
[ -f "$profile/extensions.json" ] || { echo "No Firefox profile in ${firefox_dir}." >&2; exit 1; }
echo "Profile: ${profile}"

python3 - "$profile" "$settings_source" "$out/policies.json" /ctx/config/school.env <<'PY'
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

# 3. The versions of the extensions and language packs, for the build log.
for addon in json.load(open(f"{profile}/extensions.json"))["addons"]:
    if addon.get("location") in ("app-profile", "app-system-share", "app-system-defaults") or addon["id"].startswith("langpack-"):
        print(f"In the template: {addon['id']} {addon['version']} ({addon.get('location')}, active={addon.get('active')})")

if errors:
    sys.exit("\n".join(errors))
PY

# The image stores files without their modification time (OSTree sets it to
# 0, also in the home template and so in the profile copied from it).
# Firefox then sees that the add-on files changed since it recorded them and
# registers all add-ons again at the start, too late for the first page: the
# first new tab after every boot was in English (VM test). So set the times
# to 0 here and start Firefox once more, so that it records the add-ons as
# they will be on the devices.
find "$firefox_dir" -exec touch -h -d @0 {} +
echo "Starting Firefox again to record the add-ons as the image stores them"
start_firefox
sleep 30
python3 /tmp/firefox-quit.py "$firefox_pid" || { cat /tmp/firefox-build.log >&2; exit 1; }
wait "$firefox_pid" || true
python3 - "$profile" "$settings_source" <<'PY'
"""Checks that the extension settings written above survived the second start."""
import json, sqlite3, sys
profile, settings_file = sys.argv[1:]
db = sqlite3.connect(f"file:{profile}/storage-sync-v2.sqlite?mode=ro", uri=True)
for ext_id, values in json.load(open(settings_file)).items():
    data = json.loads(db.execute("SELECT data FROM storage_sync_data WHERE ext_id = ?", (ext_id,)).fetchone()[0])
    changed = [key for key, value in values.items() if data.get(key) != value]
    if changed:
        sys.exit(f"{ext_id} changed its settings {changed} at the second start.")
print("Extension settings unchanged after the second start.")
PY

# Files that only describe the build run (session, crash and telemetry data,
# lock files, caches). The rest is the profile as Firefox left it.
rm -rf "$appdata/cache" "$appdata/.local" \
    "$firefox_dir/Crash Reports" "$firefox_dir/Pending Pings" \
    "$profile/lock" "$profile/.parentlock" \
    "$profile/sessionstore.jsonlz4" "$profile/sessionstore-backups" "$profile/sessionCheckpoints.json" \
    "$profile/crashes" "$profile/minidumps" "$profile/datareporting" "$profile/saved-telemetry-pings" \
    "$profile/startupCache" "$profile/cache2" "$profile/thumbnails" "$profile/shader-cache" \
    "$profile/storage/temporary" "$profile/storage/to-be-removed" "$profile/Telemetry.ShutdownTime.txt"
find "$profile" \( -name '*-wal' -o -name '*-shm' \) -size 0 -delete

# Only the Firefox directory, at its place below the home directory (Flatpak
# creates the rest of ~/.var/app/org.mozilla.firefox itself).
relative=${firefox_dir#"$home"/}
install -d "$out/home/$(dirname "$relative")"
cp -a "$firefox_dir" "$out/home/$relative"
du -sh "$out/home/$relative"
rm -rf "$home" /app /etc/firefox "$FLATPAK_USER_DIR" /tmp/firefox-build.log /tmp/firefox-quit.py
