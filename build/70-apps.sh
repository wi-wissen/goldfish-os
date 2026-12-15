#!/usr/bin/env bash
# The apps of Goldfish OS (SPEC "Apps"): Flatpak apps from config/flatpaks.list,
# installed on the devices by goldfish-apps.service, not in the image.
#
# - Checks that every entry of flatpaks.list exists at its source: a Flathub
#   app ID on Flathub, a .flatpakref URL at the remote it names. The build
#   fails otherwise, so a typo or an app that was removed from Flathub is
#   noticed here and not on the devices.
# - Ships the list, the Flatpak overrides from config/flatpak-overrides/ and
#   the default apps for file types (config/mimeapps.list).
# - Flathub is configured system-wide by
#   /usr/share/flatpak/remotes.d/flathub.flatpakrepo (from system/), which
#   Flatpak applies by itself. Fedora's own Flatpak remote is not added.
# The firewall rules for the apps (LocalSend, Network Displays) are in
# system/usr/lib/firewalld/zones/.
set -euo pipefail

list=/ctx/config/flatpaks.list
flathub_repo=/usr/share/flatpak/remotes.d/flathub.flatpakrepo
arch=$(flatpak --default-arch)

fail() {
    echo "config/flatpaks.list: $*" >&2
    exit 1
}

# Runs a command up to 5 times, waiting longer after each failure, so that a
# short network problem at Flathub does not fail the build.
retry() {
    local attempt
    for attempt in 1 2 3 4 5; do
        if "$@"; then
            return 0
        fi
        echo "Attempt ${attempt} failed: $*" >&2
        [ "$attempt" -lt 5 ] && sleep $((attempt * 10))
    done
    return 1
}

# Entries without comments and blank lines.
mapfile -t entries < <(sed -e 's/#.*//' -e 's/[[:space:]]//g' "$list" | grep -v '^$' || true)
[ "${#entries[@]}" -gt 0 ] || fail "the list is empty."

# A Flatpak installation of its own in /tmp, so that the image's
# /var/lib/flatpak stays empty (it is created on the device).
export XDG_DATA_HOME=/tmp/flatpak-check
rm -rf "$XDG_DATA_HOME"
check_flatpak() { flatpak --user "$@"; }

check_flatpak remote-add flathub "$flathub_repo"
# Writes the refs (app/ID/ARCH/BRANCH, runtime/...) of a remote to a file.
list_refs() { check_flatpak remote-ls --columns=ref "$1" > "$2"; }

echo "Reading the list of refs on Flathub"
retry list_refs flathub /tmp/flathub-refs ||
    fail "could not read the list of apps from Flathub (network problem?). Run the build again."
[ -s /tmp/flathub-refs ] || fail "Flathub returned an empty list of apps."

# Prints the ref of ID in a list of refs (app/ID/ARCH/BRANCH or runtime/...).
find_ref() { # id refs-file
    awk -v id="$1" -v arch="$arch" -F/ '$2 == id && $3 == arch { print; exit }' "$2"
}

# Warns if the ref is marked end-of-life (it still installs, but gets no
# more updates; Flathub then names its successor).
warn_eol() { # remote ref
    local info
    info=$(retry check_flatpak remote-info "$1" "$2") || fail "could not read the details of $2 from $1."
    if grep -q -i 'end-of-life' <<< "$info"; then
        echo "::warning::config/flatpaks.list: $2 is end-of-life: $(grep -i 'end-of-life' <<< "$info" | tr -s ' ')"
    fi
}

# Appends the URLs an app downloads at installation (Flatpak's "extra data",
# uri= and uriN= in its metadata) to /tmp/extra-data.tsv, for the list of
# hosts a device needs (build/required-hosts.py).
: > /tmp/extra-data.tsv
extra_data() { # remote ref
    local metadata
    metadata=$(retry check_flatpak remote-info --show-metadata "$1" "$2") ||
        fail "could not read the metadata of $2 from $1."
    awk -F= -v id="$(cut -d / -f 2 <<< "$2")" '
        /^\[/ { group = $0; next }
        group ~ /^\[Extra Data/ && $1 ~ /^uri[0-9]*$/ { sub(/^[^=]*=/, ""); print id "\t" $0 }
    ' <<< "$metadata" >> /tmp/extra-data.tsv
}

errors=0
number=0
for entry in "${entries[@]}"; do
    number=$((number + 1))
    case "$entry" in
        https://*.flatpakref)
            # An app from another source: the .flatpakref names the app, its
            # branch, the remote's URL and its signing key. The devices install
            # from the copy in config/flatpakrefs/ (same file name), so that
            # they trust the key in the repository and download nothing but
            # the app. The build fails if the copy differs from the file at
            # the URL: then check the new file (a changed GPGKey means a new
            # signing key) and replace the copy.
            ref_file=/ctx/config/flatpakrefs/${entry##*/}
            if [ ! -f "$ref_file" ]; then
                echo "config/flatpaks.list: ${entry} has no copy config/flatpakrefs/${entry##*/}; download it and check it." >&2
                errors=1
                continue
            fi
            upstream=/tmp/flatpakref-${number}
            if ! retry curl --fail --silent --show-error --location --proto =https --proto-redir =https \
                --max-time 60 --output "$upstream" "$entry"; then
                echo "config/flatpaks.list: cannot download ${entry}" >&2
                errors=1
                continue
            fi
            if ! cmp -s "$ref_file" "$upstream"; then
                echo "config/flatpaks.list: config/flatpakrefs/${entry##*/} differs from ${entry}:" >&2
                diff "$ref_file" "$upstream" >&2 || true
                errors=1
                continue
            fi
            value() { sed -n "s/^$1=//p" "$ref_file" | head -n 1 | tr -d '\r'; }
            id=$(value Name)
            branch=$(value Branch)
            url=$(value Url)
            key=$(value GPGKey)
            if ! grep -q '^\[Flatpak Ref\]' "$ref_file" || [ -z "$id" ] || [ -z "$url" ] || [ -z "$key" ]; then
                echo "config/flatpaks.list: ${entry} is not a .flatpakref file with Name, Url and GPGKey." >&2
                errors=1
                continue
            fi
            remote=source-${number}
            base64 -d <<< "$key" > "/tmp/flatpakref-${number}.gpg"
            check_flatpak remote-add --gpg-import="/tmp/flatpakref-${number}.gpg" "$remote" "$url"
            if ! retry list_refs "$remote" "/tmp/refs-${number}"; then
                echo "config/flatpaks.list: cannot read the apps of ${url} (from ${entry})." >&2
                errors=1
                continue
            fi
            ref=$(find_ref "$id" "/tmp/refs-${number}")
            if [ -z "$ref" ] || { [ -n "$branch" ] && [ "${ref##*/}" != "$branch" ]; }; then
                echo "config/flatpaks.list: ${id} (branch ${branch:-any}) is not at ${url} (from ${entry})." >&2
                errors=1
                continue
            fi
            warn_eol "$remote" "$ref"
            extra_data "$remote" "$ref"
            echo "OK ${entry}: ${ref} at ${url}"
            ;;
        *://*)
            echo "config/flatpaks.list: '${entry}' is a URL but not an https URL of a .flatpakref file." >&2
            errors=1
            ;;
        *)
            # Flatpak IDs are reverse DNS names: at least three parts.
            if ! [[ "$entry" =~ ^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}$ ]]; then
                echo "config/flatpaks.list: '${entry}' is not a Flatpak ID such as org.gnome.Calculator." >&2
                errors=1
                continue
            fi
            ref=$(find_ref "$entry" /tmp/flathub-refs)
            if [ -z "$ref" ]; then
                echo "config/flatpaks.list: ${entry} is not on Flathub (check the ID on https://flathub.org)." >&2
                errors=1
                continue
            fi
            warn_eol flathub "$ref"
            extra_data flathub "$ref"
            echo "OK ${entry}: ${ref} on Flathub"
            ;;
    esac
done
[ "$errors" -eq 0 ] || exit 1
echo "All ${#entries[@]} entries of config/flatpaks.list exist at their source."

# The names of the apps, for goldfish-apps' notice and Device Info when an app
# could not be installed ("Concat: ..." rather than "app.concat.editor"):
# Flathub's AppStream data in the default language and the languages of
# LANGUAGES, the Title= of a .flatpakref. An app without a name there is shown
# by the last part of its ID.
retry check_flatpak update --appstream flathub ||
    fail "could not read the app names from Flathub (network problem?). Run the build again."
languages=$(bash /ctx/system/usr/libexec/goldfish/env-value /ctx/config/school.env LANGUAGES)
python3 - "$XDG_DATA_HOME/flatpak/appstream/flathub/$arch/active/appstream.xml.gz" "$languages" \
    /ctx/config/flatpakrefs "${entries[@]}" > /tmp/app-titles.json <<'PY'
import gzip
import json
import os
import sys
import xml.etree.ElementTree as ET

appstream, languages, refs_dir, entries = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
wanted_languages = [lang.strip().split("_")[0] for lang in languages.split(",") if lang.strip()]
LANG = "{http://www.w3.org/XML/1998/namespace}lang"
ids, titles = [], {}
for entry in entries:
    if "://" in entry:
        values = {}
        with open(os.path.join(refs_dir, entry.rsplit("/", 1)[-1]), encoding="utf-8") as f:
            for line in f:
                key, _, value = line.strip().partition("=")
                values.setdefault(key, value)
        if values.get("Title"):
            titles[values["Name"]] = {"C": values["Title"]}
    else:
        ids.append(entry)
for _, element in ET.iterparse(gzip.open(appstream)):
    if element.tag != "component":
        continue
    app_id = (element.findtext("id") or "").removesuffix(".desktop")
    if app_id in ids:
        names = {name.get(LANG, "C"): name.text for name in element.findall("name") if name.text}
        titles[app_id] = {lang: names[lang] for lang in ["C"] + wanted_languages if lang in names}
    element.clear()
json.dump(titles, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
PY
echo "App names: $(python3 -c 'import json, sys; print(", ".join(v["C"] for v in json.load(open(sys.argv[1])).values()))' /tmp/app-titles.json)"
install -D -m 0644 /tmp/app-titles.json /usr/share/goldfish/app-titles.json

# The sources a device needs on the internet and their hosts (image registry,
# Flathub, the other sources of the list, the hosts of extra data), checked
# by the installer and by goldfish-apps (goldfish_hosts.py).
echo "Extra data: $(cut -f 2 /tmp/extra-data.tsv | tr '\n' ' ')"
python3 -B /ctx/build/required-hosts.py /ctx/config/school.env "$flathub_repo" /ctx/config/flatpakrefs \
    /tmp/extra-data.tsv "${entries[@]}" > /tmp/required-hosts.json
install -D -m 0644 /tmp/required-hosts.json /usr/share/goldfish/required-hosts.json
rm -rf "$XDG_DATA_HOME" /tmp/flathub-refs /tmp/flatpakref-* /tmp/refs-* /tmp/app-titles.json \
    /tmp/extra-data.tsv /tmp/required-hosts.json

install -D -m 0644 "$list" /usr/share/goldfish/flatpaks.list
# The .flatpakref files of the apps from other sources (checked above).
install -d -m 0755 /usr/share/goldfish/flatpakrefs
for file in /ctx/config/flatpakrefs/*.flatpakref; do
    [ -f "$file" ] || continue
    install -m 0644 "$file" /usr/share/goldfish/flatpakrefs/
done

# Flatpak overrides, one file per app ID (flatpak-override(1)). goldfish-apps
# copies them to /var/lib/flatpak/overrides/ on the device, because Flatpak
# reads system-wide overrides only there.
install -d -m 0755 /usr/share/goldfish/flatpak-overrides
for file in /ctx/config/flatpak-overrides/*; do
    [ -f "$file" ] || continue
    name=$(basename "$file")
    [[ "$name" =~ ^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}$ ]] ||
        { echo "config/flatpak-overrides/${name}: the file name must be a Flatpak app ID." >&2; exit 1; }
    python3 - "$file" <<'PY'
import sys
from gi.repository import GLib
keyfile = GLib.KeyFile()
keyfile.load_from_file(sys.argv[1], GLib.KeyFileFlags.NONE)  # fails on a syntax error
PY
    install -m 0644 "$file" /usr/share/goldfish/flatpak-overrides/
done

# Default apps for file types, for every account. /etc/xdg comes before
# Fedora's own lists in /usr/share/applications.
install -D -m 0644 /ctx/config/mimeapps.list /etc/xdg/mimeapps.list

# Fedora would add its own Flatpak remote (registry.fedoraproject.org) at the
# first boot. Goldfish OS installs from Flathub and the sources named in
# flatpaks.list only.
systemctl disable flatpak-add-fedora-repos.service

systemctl enable goldfish-apps.service goldfish-apps-update.timer
