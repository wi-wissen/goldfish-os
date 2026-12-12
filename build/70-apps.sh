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
# - The firewall zone that Network Displays uses for Miracast.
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

errors=0
number=0
for entry in "${entries[@]}"; do
    number=$((number + 1))
    case "$entry" in
        https://*.flatpakref)
            # An app from another source: the .flatpakref names the app, its
            # branch, the remote's URL and its signing key.
            ref_file=/tmp/flatpakref-${number}
            if ! retry curl --fail --silent --show-error --location --max-time 60 --output "$ref_file" "$entry"; then
                echo "config/flatpaks.list: cannot download ${entry}" >&2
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
            echo "OK ${entry}: ${ref} on Flathub"
            ;;
    esac
done
rm -rf "$XDG_DATA_HOME" /tmp/flathub-refs /tmp/flatpakref-* /tmp/refs-*
[ "$errors" -eq 0 ] || exit 1
echo "All ${#entries[@]} entries of config/flatpaks.list exist at their source."

install -D -m 0644 "$list" /usr/share/goldfish/flatpaks.list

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

# Network Displays connects to Miracast projectors over Wi-Fi Direct and
# puts that connection into this firewall zone (upstream's zone file
# data/P2P-WiFi-Display.xml of gnome-network-displays). The app would create
# the zone itself on first use, which needs the admin password; shipped here,
# it exists already.
install -d -m 0755 /usr/lib/firewalld/zones
cat > /usr/lib/firewalld/zones/P2P-WiFi-Display.xml <<'XML'
<?xml version="1.0" encoding="utf-8"?>
<zone target="ACCEPT">
  <short>GNOME Network Displays WiFi-Display</short>
  <description>A zone intended to be used by GNOME Network Displays when establishing P2P connections to Wi-Fi Display (Miracast) sinks.</description>
  <service name="dhcp"/>
  <service name="dns"/>
  <port port="7236" protocol="tcp"/>
  <protocol value="icmp"/>
  <protocol value="ipv6-icmp"/>
  <rule priority="32767">
    <reject/>
  </rule>
</zone>
XML
chmod 0644 /usr/lib/firewalld/zones/P2P-WiFi-Display.xml
firewall-offline-cmd --info-zone=P2P-WiFi-Display

systemctl enable goldfish-apps.service goldfish-apps-update.timer
