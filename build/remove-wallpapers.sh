#!/usr/bin/env bash
# Removes the wallpapers of GNOME and Fedora: Settings -> Appearance would
# offer them (it lists the pictures named in
# /usr/share/gnome-background-properties/*.xml), but the shared account
# cannot set a wallpaper there (locked, config/dconf/schule.d/locks/), and
# the only choice a person has is the school's selection in "Darstellung"
# (server/install-wallpapers.py). The packages that own these lists are
# removed as a whole; nothing else may depend on them ("rpm -e --test"),
# and nothing they pulled in is removed with them. The desktop's wallpaper
# is the school's own (config/wallpaper.jpg), never one of these.
#
# Called by build/20-remove-packages.sh, and by the fast VM test's overlay
# (.github/test-vm/overlay.sh). Does nothing if no such list is installed.
set -euo pipefail
shopt -s nullglob

lists=(/usr/share/gnome-background-properties/*.xml)
if [ ${#lists[@]} -eq 0 ]; then
    echo "No wallpaper lists of GNOME or Fedora installed."
    exit 0
fi
mapfile -t packages < <(rpm -qf --queryformat '%{NAME}\n' "${lists[@]}" | sort -u)
echo "Removing the wallpapers of: ${packages[*]}"
rpm -e --test "${packages[@]}"
dnf5 remove -y --setopt=clean_requirements_on_remove=False "${packages[@]}"
lists=(/usr/share/gnome-background-properties/*.xml)
if [ ${#lists[@]} -ne 0 ]; then
    echo "Wallpaper lists are still installed: ${lists[*]}" >&2
    exit 1
fi
rm -rf /run/dnf /var/lib/dnf/repos
