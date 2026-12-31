#!/usr/bin/env bash
# Runs in the Containerfile next to it: installs the branch's system/ files
# and what the reset of the shared account needs besides (a small part of
# .github/test-vm/overlay.sh, without anything from the network).
set -euo pipefail
cd /ctx/system
find . -mindepth 1 -type d | while IFS= read -r path; do
    [ -d "/${path#./}" ] || install -d -m 0755 "/${path#./}"
done
find . -type f | while IFS= read -r path; do
    case "$path" in
        ./usr/bin/* | ./usr/libexec/*) mode=0755 ;;
        *) mode=0644 ;;
    esac
    install -m "$mode" "$path" "/${path#./}"
done
rm -rf /usr/share/goldfish/downloads-note
cp -R /ctx/config/downloads-note /usr/share/goldfish/downloads-note
systemctl enable goldfish-rename-account.service goldfish-home-cleanup.timer goldfish-printer-filter.service
bash /ctx/build/login-lock.sh
# No downloads in the test.
systemctl mask --quiet goldfish-apps.service goldfish-apps-update.timer goldfish-update-check.timer goldfish-update.timer
# A second run changes nothing.
sum=$(cat /usr/lib/pam.d/gdm-* | sha256sum)
bash /ctx/build/login-lock.sh
[ "$sum" = "$(cat /usr/lib/pam.d/gdm-* | sha256sum)" ]
# The order of the units.
problems=$(systemd-analyze verify --man=no graphical.target user-runtime-dir@1000.service user@1000.service \
    goldfish-guest-session.service goldfish-home-cleanup.service goldfish-home-cleanup.timer goldfish-printer-filter.service avahi-daemon.service 2>&1 | grep -iE 'ordering cycle|goldfish' || true)
[ -z "$problems" ] || { echo "$problems" >&2; exit 1; }
