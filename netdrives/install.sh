#!/usr/bin/env bash
# Installs "My files" (goldfish-netdrives) into the image: sign in once in the
# shared account's session to get the network drives of the school server or
# a WebDAV cloud. Called by build/85-netdrives.sh.
#
# Everything of this optional part lives in netdrives/. To build an image
# without it, delete netdrives/, build/85-netdrives.sh and the line
# "COPY netdrives /netdrives" in the Containerfile. With it in the image but
# without /etc/goldfish/config/netdrives.json on the device, nothing of it
# shows; only the volume monitor that names the drives in Files
# (goldfish-netdrives-volumes) answers the programs, with an empty list.
#
#   install.sh [SOURCE-DIR]    (default: the directory of this script)
set -euo pipefail

src=${1:-$(cd "$(dirname "$0")" && pwd)}
uuid=goldfish-netdrives@wi-wissen.github.io
ext_dir=/usr/share/gnome-shell/extensions/${uuid}

# The program (GTK 4 / libadwaita with the system Python; GIO and gvfs with
# its smb and WebDAV backends are part of Fedora Silverblue).
rpm -q gvfs gvfs-smb python3-gobject libadwaita gtk4
install -D -m 0755 "$src/goldfish-netdrives" /usr/libexec/goldfish-netdrives/goldfish-netdrives
python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' /usr/libexec/goldfish-netdrives/goldfish-netdrives
# The program's check runs with the image's Python. The format is that of
# netdrives.json in the configuration package; its example is
# installer/stick/examples/netdrives.json, which build/check-config-docs.py
# also checks with this program.
printf '%s\n' '[{"name": "S", "drives": [{"name": "D", "url": "smb://srv/{user}$"}]}]' > /tmp/netdrives-check.json
/usr/libexec/goldfish-netdrives/goldfish-netdrives --check /tmp/netdrives-check.json
rm /tmp/netdrives-check.json

# Its window's name and icon (no start menu entry), and the user unit that
# starts it in the session of schule if the configuration file exists.
install -D -m 0644 "$src/io.github.wi_wissen.GoldfishOS.NetDrives.desktop" \
    /usr/share/applications/io.github.wi_wissen.GoldfishOS.NetDrives.desktop
install -D -m 0644 "$src/goldfish-netdrives.service" /usr/lib/systemd/user/goldfish-netdrives.service
systemctl --global enable goldfish-netdrives.service

# The drives' names in Files and the file dialogs: a gvfs remote volume
# monitor (goldfish-netdrives-volumes), registered with gvfs by its
# .monitor file and started by D-Bus activation in every session (the
# name lies under org.gtk.vfs., which Flatpak apps with access to gvfs may
# reach). The proxy of gvfs takes at most 10 monitors.
install -D -m 0755 "$src/goldfish-netdrives-volumes" /usr/libexec/goldfish-netdrives/goldfish-netdrives-volumes
python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' /usr/libexec/goldfish-netdrives/goldfish-netdrives-volumes
install -D -m 0644 "$src/goldfish-netdrives.monitor" /usr/share/gvfs/remote-volume-monitors/goldfish-netdrives.monitor
install -D -m 0644 "$src/org.gtk.vfs.GoldfishNetDrivesVolumeMonitor.service" \
    /usr/share/dbus-1/services/org.gtk.vfs.GoldfishNetDrivesVolumeMonitor.service
install -D -m 0644 "$src/goldfish-netdrives-volumes.service" /usr/lib/systemd/user/goldfish-netdrives-volumes.service
monitors=$(find /usr/share/gvfs/remote-volume-monitors -name '*.monitor' | wc -l)
[ "$monitors" -le 10 ] || { echo "gvfs takes at most 10 volume monitors, the image has ${monitors}" >&2; exit 1; }

# The panel indicator: a GNOME Shell extension that shows something only
# while goldfish-netdrives runs (see extension/extension.js).
rm -rf "$ext_dir"
install -d -m 0755 "$ext_dir"
install -m 0644 "$src"/extension/metadata.json "$src"/extension/extension.js "$src"/extension/stylesheet.css "$ext_dir/"
shell_major=$(rpm -q --queryformat '%{VERSION}' gnome-shell | cut -d . -f 1)
python3 - "$ext_dir/metadata.json" "$uuid" "$shell_major" <<'PY'
import json, sys
path, uuid, shell = sys.argv[1:]
meta = json.load(open(path))
if meta.get("uuid") != uuid:
    sys.exit(f"{path}: uuid is {meta.get('uuid')!r}, expected {uuid!r}")
if shell not in meta.get("shell-version", []):
    sys.exit(f"{uuid} supports GNOME Shell {meta.get('shell-version')}, not {shell}: "
             "check netdrives/extension/extension.js against the new Shell and add the version.")
print(f"{uuid}: GNOME Shell {shell} supported")
PY

# The extension is switched on for every account, next to Dash to Panel and
# ArcMenu (the list is locked for schule): config/dconf/local.d/ sets the
# list, and this adds the extension to it in a file of its own, read after
# the others. Without goldfish-netdrives running, the extension adds nothing
# to the panel.
python3 - "$uuid" <<'PY'
import glob, os, sys
from gi.repository import GLib
uuid = sys.argv[1]
value = None
for path in sorted(glob.glob("/etc/dconf/db/local.d/*")):
    if not os.path.isfile(path) or path.endswith("95-goldfish-netdrives"):
        continue
    keyfile = GLib.KeyFile()
    keyfile.load_from_file(path, GLib.KeyFileFlags.NONE)
    try:
        value = keyfile.get_value("org/gnome/shell", "enabled-extensions")
    except GLib.Error:  # not in this file
        pass
if value is None:
    sys.exit("no enabled-extensions in /etc/dconf/db/local.d/")
extensions = GLib.Variant.parse(GLib.VariantType("as"), value, None, None).unpack()
if uuid not in extensions:
    extensions.append(uuid)
with open("/etc/dconf/db/local.d/95-goldfish-netdrives", "w", encoding="utf-8") as f:
    f.write("# Written by netdrives/install.sh: the extensions of config/dconf/local.d/\n"
            "# and the panel indicator of goldfish-netdrives.\n"
            "[org/gnome/shell]\n"
            f"enabled-extensions={GLib.Variant('as', extensions).print_(False)}\n")
print("enabled-extensions:", extensions)
PY
dconf update
test -s /etc/dconf/db/local
