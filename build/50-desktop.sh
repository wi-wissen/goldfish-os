#!/usr/bin/env bash
# The Windows-like desktop of Goldfish OS (SPEC "Desktop"):
#
# - Dash to Panel (taskbar at the bottom) and ArcMenu (start menu on the
#   Super key) as system-wide GNOME Shell extensions, and Goldfish's own
#   goldfish-desktop-start (the session starts on the desktop),
# - the GTK 3 theme adw-gtk3,
# - the wallpaper from WALLPAPER in config/school.env,
# - the goldfish logo in Settings -> About and on the login screen,
# - printers found in the network, BitLocker USB sticks,
# - the desktop defaults and locks from config/dconf/, compiled into the
#   system dconf databases.
set -euo pipefail

school_env=/ctx/config/school.env

# Reads KEY from school.env, without running the file as shell code (the
# shared reader, see system/usr/libexec/goldfish/env-value).
school_value() {
    bash /ctx/system/usr/libexec/goldfish/env-value "$school_env" "$1"
}

# --- GNOME Shell extensions --------------------------------------------------

# Dash to Panel and the GTK 3 theme come from Fedora.
dnf5 install -y gnome-shell-extension-dash-to-panel adw-gtk3-theme

# ArcMenu is not packaged in Fedora. Its release from extensions.gnome.org,
# where the upstream project (https://gitlab.com/arcmenu/ArcMenu, GPL-2.0)
# publishes it, is pinned here by version and checksum. To update: look up the
# version_tag for the new GNOME Shell version with
#   https://extensions.gnome.org/extension-info/?uuid=arcmenu@arcmenu.com&shell_version=<major>
# and replace both values.
arcmenu_uuid=arcmenu@arcmenu.com
arcmenu_version_tag=75483 # ArcMenu 70.0 (extensions.gnome.org version 74), GNOME Shell 45-51
arcmenu_sha256=ef414c90dcb5f2b0c6ccb5f8e59fd9963c584789d3d8d26740ddb731100c4b40

curl --fail --silent --show-error --location --proto =https --proto-redir =https --retry 3 --output /tmp/arcmenu.zip \
    "https://extensions.gnome.org/download-extension/${arcmenu_uuid}.shell-extension.zip?version_tag=${arcmenu_version_tag}"
echo "${arcmenu_sha256}  /tmp/arcmenu.zip" | sha256sum --check --strict -
arcmenu_dir=/usr/share/gnome-shell/extensions/${arcmenu_uuid}
rm -rf "$arcmenu_dir"
install -d -m 0755 "$arcmenu_dir"
unzip -q /tmp/arcmenu.zip -d "$arcmenu_dir"
chmod -R u=rwX,go=rX "$arcmenu_dir"
# The extension loads its settings schema from its own schemas/ directory
# (GNOME Shell does not fall back to the system schemas when that directory
# exists), so compile it there. Also install it system-wide, so that gsettings
# and the check of config/dconf/ below know its keys.
glib-compile-schemas --strict "$arcmenu_dir/schemas"
install -m 0644 "$arcmenu_dir/schemas/org.gnome.shell.extensions.arcmenu.gschema.xml" /usr/share/glib-2.0/schemas/
glib-compile-schemas --strict /usr/share/glib-2.0/schemas

# GNOME Shell does not load an extension whose metadata does not name the
# running Shell version. Fail here instead of shipping a desktop without
# taskbar or start menu (for example after moving to the next Fedora release).
# goldfish-desktop-start and goldfish-day (system/usr/share/gnome-shell/extensions/)
# are Goldfish's own: check their code against the new Shell, then add the version.
shell_major=$(rpm -q --queryformat '%{VERSION}' gnome-shell | cut -d . -f 1)
for uuid in dash-to-panel@jderose9.github.com "$arcmenu_uuid" goldfish-desktop-start@wi-wissen.github.io \
    goldfish-day@wi-wissen.github.io; do
    metadata=/usr/share/gnome-shell/extensions/${uuid}/metadata.json
    python3 - "$metadata" "$uuid" "$shell_major" <<'PY'
import json, sys
path, uuid, shell = sys.argv[1:]
meta = json.load(open(path))
if meta.get("uuid") != uuid:
    sys.exit(f"{path}: uuid is {meta.get('uuid')!r}, expected {uuid!r}")
if shell not in meta.get("shell-version", []):
    sys.exit(f"{uuid} version {meta.get('version')} supports GNOME Shell "
             f"{meta.get('shell-version')}, not {shell}. Update it in build/50-desktop.sh.")
print(f"{uuid}: version {meta.get('version')}, GNOME Shell {shell} supported")
PY
done

# Goldfish OS's own extension for the login screen (power buttons, installed
# from system/): it names exactly the Shell version it was written for, so a
# new GNOME release switches it off instead of breaking the login screen, and
# the build fails here until it is checked and its version added.
greeter_power=/usr/share/gnome-shell/extensions/goldfish-greeter-power@wi-wissen.github.io/metadata.json
python3 - "$greeter_power" "$shell_major" <<'PY'
import json, sys
path, shell = sys.argv[1:]
meta = json.load(open(path))
if meta.get("shell-version") != [shell]:
    sys.exit(f"{path}: shell-version is {meta.get('shell-version')}, the image has GNOME Shell {shell}. "
             "Check extension.js against the new Shell (it adds to LoginDialog._bottomButtonGroup of "
             "js/gdm/loginDialog.js) and set the version.")
if meta.get("session-modes") != ["gdm"]:
    sys.exit(f"{path}: session-modes must be exactly ['gdm'] (the login screen only)")
print(f"{meta['uuid']}: GNOME Shell {shell}, login screen only")
PY

# --- Wallpaper ---------------------------------------------------------------

# The image carries the school's default; a device may replace it with
# /etc/goldfish/config/wallpaper.jpg (from the configuration package, written
# by goldfish-apply-setup). goldfish-wallpaper.service points
# /run/goldfish/wallpaper.jpg, which the dconf default names, to the right one
# at every boot.
wallpaper=$(school_value WALLPAPER)
[ -n "$wallpaper" ] && [ -f "/ctx/config/${wallpaper}" ] || {
    echo "config/school.env: WALLPAPER='${wallpaper}' is not a file in config/." >&2
    exit 1
}
python3 - "/ctx/config/${wallpaper}" <<'PY'
import sys
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
info, width, height = GdkPixbuf.Pixbuf.get_file_info(sys.argv[1])
if info is None or info.get_name() != "jpeg":
    sys.exit(f"config/{sys.argv[1].rsplit('/', 1)[1]}: the wallpaper must be a JPEG picture.")
print(f"Wallpaper: {width}x{height} JPEG")
PY
install -D -m 0644 "/ctx/config/${wallpaper}" /usr/share/goldfish/wallpaper.jpg
# The wallpaper selection of config/wallpapers/ with thumbnails and names,
# and their credits and licence next to them: desktop.json "appearance"
# chooses from it for the device, "Darstellung" for a person signed in to
# the school server.
python3 /ctx/build/install-wallpapers.py /ctx/config /usr/share/backgrounds/goldfish
test -s /usr/share/backgrounds/goldfish/wallpapers.json
install -m 0644 /ctx/config/WALLPAPER-CREDITS.md /usr/share/backgrounds/goldfish/CREDITS.md

# --- Logo --------------------------------------------------------------------

# Renders an SVG from branding/ to a PNG of the given height.
render_png() { # svg height png
    python3 - "$@" <<'PY'
import sys
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
svg, height, png = sys.argv[1], int(sys.argv[2]), sys.argv[3]
GdkPixbuf.Pixbuf.new_from_file_at_scale(svg, -1, height, True).savev(png, "png", [], [])
PY
    chmod 0644 "$3"
}

# Settings -> About and the boot screen: see build/80-branding.sh.

# For everything that follows LOGO=goldfish-os in os-release (see
# build/os-release.sh), the icon names GNOME looks for: the mark
# (goldfish-os, installed by build/30-system.sh), its dark variant and the
# lockup with the name ("-text").
icons=/usr/share/icons/hicolor/scalable/apps
install -m 0644 /ctx/branding/mark-dark.svg "$icons/goldfish-os-dark.svg"
install -m 0644 /ctx/branding/logo-horizontal.svg "$icons/goldfish-os-text.svg"
install -m 0644 /ctx/branding/logo-horizontal-dark.svg "$icons/goldfish-os-text-dark.svg"
gtk-update-icon-cache --force --quiet /usr/share/icons/hicolor

# Login screen (seen when someone logs out, for example to log in as admin);
# config/dconf/gdm.d/ points to this file.
render_png /ctx/branding/logo-horizontal-dark.svg 48 /usr/share/pixmaps/goldfish-gdm-logo.png

# --- Printing ----------------------------------------------------------------

# CUPS itself shows driverless network printers (IPP Everywhere, AirPrint)
# that it finds with DNS-SD (Avahi) in print dialogs that ask it. cups-browsed
# also creates a local queue for each of them, so that every app sees them,
# including Flatpak apps that cannot browse the network themselves. Printers
# that the admin adds stay in /etc/cups, which is kept across updates.
sed -i -E 's/^BrowseRemoteProtocols .*/BrowseRemoteProtocols dnssd/' /etc/cups/cups-browsed.conf
cat >> /etc/cups/cups-browsed.conf <<'EOF'

# Goldfish OS (build/50-desktop.sh): create local queues for driverless
# network printers found with DNS-SD.
CreateIPPPrinterQueues Driverless
EOF
grep -q '^BrowseRemoteProtocols dnssd$' /etc/cups/cups-browsed.conf

# Optional: which printers in the network get a queue, from
# config/printer-discovery.conf (empty by default: all of them). Only the
# cups-browsed directives for this are accepted.
if grep -v -E '^[[:space:]]*(#|$)' /ctx/config/printer-discovery.conf |
    grep -v -E '^(BrowseAllow|BrowseDeny|BrowseOrder|BrowseFilter)[[:space:]]+[^[:space:]]'; then
    echo "config/printer-discovery.conf: only BrowseAllow, BrowseDeny, BrowseOrder and BrowseFilter lines are allowed (see above)." >&2
    exit 1
fi
{
    echo
    echo "# Goldfish OS: from config/printer-discovery.conf."
    grep -v -E '^[[:space:]]*(#|$)' /ctx/config/printer-discovery.conf || true
} >> /etc/cups/cups-browsed.conf

# The next pupil uses the same account, so CUPS keeps no history and no files
# of finished print jobs (the print queue would show their titles).
cat >> /etc/cups/cupsd.conf <<'EOF'

# Goldfish OS (build/50-desktop.sh): no history and no files of finished
# print jobs; the next user of the shared account would see them.
PreserveJobHistory No
PreserveJobFiles No
EOF
if cupsd -t 2>&1 | grep -i "unknown directive"; then
    exit 1
fi
systemctl enable cups.socket cups-browsed.service avahi-daemon.service

# --- Firewall ----------------------------------------------------------------

# mDNS (printers) and LocalSend's port 53317 are open in Goldfish's own
# firewall zone, the default zone (system/usr/lib/firewalld/zones/goldfish.xml,
# set up in build/30-system.sh).

# --- BitLocker USB sticks ------------------------------------------------------

# Files asks for the password and udisks unlocks the stick with cryptsetup,
# which reads BitLocker (BITLK). All parts are in the base image; fail if
# one ever goes missing.
rpm -q udisks2 libblockdev-crypto cryptsetup cryptsetup-libs gvfs nautilus

# --- dconf: desktop defaults and locks ---------------------------------------

# config/dconf/<db>.d/ is copied to /etc/dconf/db/<db>.d/: local.d for all
# accounts (Fedora's dconf profile "user" reads the database "local"),
# schule.d only for the shared account (its profile /etc/dconf/profile/schule
# is installed from system/), gdm.d for the login screen.
dconf_dirs=()
for dir in /ctx/config/dconf/*.d; do
    db=$(basename "$dir")
    dconf_dirs+=("/etc/dconf/db/${db}")
    install -d -m 0755 "/etc/dconf/db/${db}" "/etc/dconf/db/${db}/locks"
    find "$dir" -maxdepth 1 -type f -exec install -m 0644 -t "/etc/dconf/db/${db}" {} +
    if [ -d "$dir/locks" ]; then
        find "$dir/locks" -maxdepth 1 -type f -exec install -m 0644 -t "/etc/dconf/db/${db}/locks" {} +
    fi
done

# Dash to Panel announces a new version with a notification when its stored
# version differs from the running one, which would happen at every boot
# because the home of the shared account is new. Store the installed version.
d2p_version=$(python3 -c 'import json; print(json.load(open("/usr/share/gnome-shell/extensions/dash-to-panel@jderose9.github.com/metadata.json"))["version"])')
cat > /etc/dconf/db/local.d/90-goldfish-generated <<EOF
# Written by build/50-desktop.sh. The installed version of Dash to Panel, so
# that it does not announce itself as updated at every login.
[org/gnome/shell/extensions/dash-to-panel]
extension-version=${d2p_version}
EOF

# Pointer speeds of the shared account (TOUCHPAD_SPEED, MOUSE_SPEED in
# config/school.env, optional); checked with the rest below.
bash /ctx/build/pointer-speed.sh "$school_env" /

# Check every key and lock against the installed schemas, so that a typo in
# config/dconf/ fails the build instead of being ignored on the devices.
python3 - "${dconf_dirs[@]}" <<'PY'
import os
import sys
from gi.repository import Gio, GLib

source = Gio.SettingsSchemaSource.get_default()
by_path = {}
for schema_id in source.list_schemas(True)[0]:
    schema = source.lookup(schema_id, True)
    if schema.get_path():
        by_path[schema.get_path()] = schema

errors = []

def key_of(path, key, where):
    schema = by_path.get(path)
    if schema is None:
        errors.append(f"{where}: no schema has the path {path}")
        return None
    if not schema.has_key(key):
        errors.append(f"{where}: {schema.get_id()} has no key '{key}'")
        return None
    return schema.get_key(key)

for directory in sys.argv[1:]:
    for name in sorted(os.listdir(directory)):
        file = os.path.join(directory, name)
        if not os.path.isfile(file):
            continue
        keyfile = GLib.KeyFile()
        keyfile.load_from_file(file, GLib.KeyFileFlags.NONE)
        for group in keyfile.get_groups()[0]:
            path = "/" + group.strip("/") + "/"
            for key in keyfile.get_keys(group)[0]:
                where = f"{file} [{group}] {key}"
                settings_key = key_of(path, key, where)
                if settings_key is None:
                    continue
                text = keyfile.get_value(group, key)
                try:
                    value = GLib.Variant.parse(settings_key.get_value_type(), text, None, None)
                except GLib.Error as error:
                    errors.append(f"{where}: {text!r} is not a valid {settings_key.get_value_type().dup_string()}: {error.message}")
                    continue
                if not settings_key.range_check(value):
                    errors.append(f"{where}: {text!r} is not an allowed value")
    locks = os.path.join(directory, "locks")
    for name in sorted(os.listdir(locks)) if os.path.isdir(locks) else []:
        with open(os.path.join(locks, name), encoding="utf-8") as f:
            for number, line in enumerate(f, 1):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                path, _, key = line.rpartition("/")
                key_of(path + "/", key, f"{locks}/{name}:{number}")

if errors:
    sys.exit("Errors in the dconf settings (config/dconf/):\n  " + "\n  ".join(errors))
print("dconf settings checked against the installed schemas.")
PY

dconf update
# dconf update only reports problems as warnings; make sure the databases exist.
for dir in "${dconf_dirs[@]}"; do
    test -s "${dir%.d}"
done
test -s /etc/dconf/db/schule

# dnf leaves runtime and repository state behind that does not belong in an
# image; bootc container lint warns about it.
rm -rf /run/dnf /var/lib/dnf/repos /tmp/arcmenu.zip
