#!/usr/bin/env bash
# Remove parts of Fedora Silverblue that Goldfish OS replaces (SPEC: "GNOME
# Software, GNOME Tour and the first-run setup are removed").
#
# - GNOME Software would offer a store and install system updates on its
#   own; on Goldfish OS only goldfish-update.service updates the system.
# - GNOME Tour and the first-run setup would greet the shared account at
#   every boot, because its home directory is new each time.
# - Remote Desktop (gnome-remote-desktop), file sharing (gnome-user-share)
#   and media sharing (rygel) are the services of the "Sharing" page in
#   Settings. On a shared computer a pupil could switch on remote access with
#   a password of their own and later watch or control the session of the
#   next user. Nothing else in the image depends on them (checked with
#   "rpm -e --test"); without them, Settings shows no such switches.
# - Firefox and its language packs: Goldfish OS uses the Firefox Flatpak from
#   Flathub (config/flatpaks.list); its profile and policies come from
#   build/firefox-profile.sh and build/75-firefox.sh.
set -euo pipefail

dnf5 remove -y \
    gnome-software \
    gnome-software-rpm-ostree \
    gnome-initial-setup \
    gnome-tour \
    gnome-remote-desktop \
    gnome-user-share \
    rygel \
    firefox \
    firefox-langpacks

# dnf leaves runtime and repository state behind that does not belong in an
# image; bootc container lint warns about it.
rm -rf /run/dnf /var/lib/dnf/repos
