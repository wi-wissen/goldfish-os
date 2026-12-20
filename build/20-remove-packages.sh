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
# - Parental Controls (malcontent-control, "Kindersicherung" in the start
#   menu) and its UI library: the shared account is reset at every boot, so
#   per-account restrictions make no sense, and the app only confuses.
#   Nothing depends on them ("rpm -e --test"); malcontent and malcontent-libs
#   stay, gnome-control-center and Flatpak need them.
# - The wallpapers of GNOME and Fedora, see build/remove-wallpapers.sh.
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
    firefox-langpacks \
    malcontent-control \
    malcontent-ui-libs

# The wallpapers of GNOME and Fedora (Settings would offer them): see
# build/remove-wallpapers.sh.
bash /ctx/build/remove-wallpapers.sh

# No launcher of a removed app may be left in the start menu.
for desktop in org.gnome.Software org.gnome.Tour org.freedesktop.MalcontentControl; do
    if [ -e "/usr/share/applications/${desktop}.desktop" ]; then
        echo "${desktop}.desktop is still installed" >&2
        exit 1
    fi
done

# dnf leaves runtime and repository state behind that does not belong in an
# image; bootc container lint warns about it.
rm -rf /run/dnf /var/lib/dnf/repos
