#!/usr/bin/env bash
# Firefox (SPEC "Firefox"), second half: what the image carries for the
# Firefox Flatpak (org.mozilla.firefox from Flathub, in config/flatpaks.list,
# installed on the devices by goldfish-apps). Made in the build stage
# "firefox-profile" by build/firefox-profile.sh and mounted at /firefox-profile:
#
# - the policies, installed as /usr/share/goldfish/firefox/policies.json.
#   goldfish-firefox-policy.service adds the device's bookmarks at every boot
#   and writes the result to the extension point of the Flatpak,
#   /var/lib/flatpak/extension/org.mozilla.firefox.systemconfig/<arch>/stable/policies/policies.json
#   (mounted read-only at /app/etc/firefox in the sandbox, writable by root
#   only);
# - the profile of the shared account with the extensions, their settings and
#   the language packs, made by the same Firefox build the devices install,
#   copied into the home template at ~/.var/app/org.mozilla.firefox, where the
#   Flatpak keeps it. On the device Firefox starts with everything installed
#   and set up, offline too. The profile names the home directory
#   /var/home/schule.
#
# The Firefox RPM of the base image is removed in build/20-remove-packages.sh.
set -euo pipefail

source=/firefox-profile
template=/usr/share/goldfish/home-template

[ -f "$source/policies.json" ] && [ -d "$source/home/.var/app/org.mozilla.firefox" ] ||
    { echo "The build stage firefox-profile left no profile in ${source}." >&2; exit 1; }
cat "$source/firefox.txt"
install -D -m 0644 "$source/policies.json" /usr/share/goldfish/firefox/policies.json
install -D -m 0644 "$source/firefox.txt" /usr/share/goldfish/firefox/template-firefox.txt

install -d -m 0755 "$template/.var/app"
rm -rf "${template:?}/.var/app/org.mozilla.firefox"
cp -a "$source/home/.var/app/org.mozilla.firefox" "$template/.var/app/"
chown -R root:root "$template/.var/app/org.mozilla.firefox"
du -sh "$template/.var/app/org.mozilla.firefox"

# No Firefox RPM may come back (for example as a dependency of a package
# added later): the Flatpak is the only Firefox.
if rpm -q firefox > /dev/null 2>&1; then
    echo "The Firefox RPM is in the image; Goldfish OS uses the Flatpak only." >&2
    exit 1
fi

# Flatpak prefers an extension in the user's own installation over the
# system's, so schule could start Firefox with a policy of their own; the
# guard ends such a Firefox (see goldfish-firefox-guard).
systemctl enable goldfish-firefox-guard.service
