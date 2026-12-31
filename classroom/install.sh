#!/usr/bin/env bash
# Installs the classroom management ("Klassenraum") into the image. Called by
# build/86-classroom.sh.
#
# Everything of this optional part lives in classroom/. To build an image
# without it, delete classroom/, build/86-classroom.sh, the line
# "COPY classroom /classroom" in the Containerfile and the classroom rules
# (port 47100) in system/usr/lib/firewalld/zones/goldfish.xml. With it in
# the image but without /etc/goldfish/config/classroom.json on the device,
# nothing of it runs or shows: no service, no announcement in the network,
# no app in the menu.
#
#   install.sh [SOURCE-DIR]    (default: the directory of this script)
set -euo pipefail

src=${1:-$(cd "$(dirname "$0")" && pwd)}
uuid=goldfish-classroom@wi-wissen.github.io
ext_dir=/usr/share/gnome-shell/extensions/${uuid}
libexec=/usr/libexec/goldfish-classroom

# What it uses is part of Fedora Silverblue: OpenSSH (client and server; the
# system's sshd stays off), Avahi, GStreamer with PipeWire (webpenc is in
# plugins-bad-free), GTK 4 and libadwaita with the system Python (WebP
# pictures load through gdk-pixbuf and glycin), polkit.
rpm -q openssh-server openssh-clients avahi pipewire-gstreamer gstreamer1-plugins-good \
    gstreamer1-plugins-base gstreamer1-plugins-bad-free python3-gobject python3-cairo libadwaita gtk4 \
    glycin-loaders polkit

install -d -m 0755 "$libexec"
for program in goldfish-classroom goldfish-classroom-link goldfish-classroom-unlock goldfish-classroomd goldfish-classroom-capture \
    goldfish-classroom-session goldfish-classroom-prepare goldfish-classroom-viewer goldfish-classroom-powerd; do
    install -m 0755 "$src/$program" "$libexec/$program"
    python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$libexec/$program"
done
install -D -m 0644 "$src/goldfish_classroom.py" /usr/lib/goldfish/goldfish_classroom.py
install -D -m 0644 "$src/goldfish_rfb.py" /usr/lib/goldfish/goldfish_rfb.py

# The pictures need GStreamer's pipewiresrc, webpenc (overview), appsink
# and videoconvert (the large view's full picture); the large view's JPEG
# tiles are written with GdkPixbuf.
gst-inspect-1.0 pipewiresrc webpenc appsink videoscale videoconvert > /dev/null
python3 -c 'import gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf, GLib
p = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(48)), GdkPixbuf.Colorspace.RGB, False, 8, 4, 4, 12)
assert p.save_to_bufferv("jpeg", ["quality"], ["70"])[1][:2] == b"\xff\xd8"'

# Power, internet block, drive lock, signs, Wake-on-LAN (stage 2).
# "Bildschirm zeigen": goldfish_classroom_show*.py; the pane "Alle Geräte": goldfish_classroom_sidebar.py.
for module in goldfish_classroom_controls goldfish_classroom_devices goldfish_classroom_kiosk_app goldfish_classroom_layout goldfish_classroom_room goldfish_classroom_signs \
    goldfish_classroom_wol goldfish_classroom_show goldfish_classroom_show_app goldfish_classroom_show_pupil \
    goldfish_classroom_sidebar goldfish_classroom_webfilter goldfish_classroom_webfilter_app \
    goldfish_classroom_webfilter_pupil; do
    install -m 0644 "$src/$module.py" "/usr/lib/goldfish/$module.py"
    python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "/usr/lib/goldfish/$module.py"
done
# The internet block: a firewalld policy, shipped disabled and enabled in
# the runtime configuration only (goldfish_classroom_controls.py).
install -D -m 0644 "$src/system/goldfish-classroom-nointernet.xml" \
    /usr/lib/firewalld/policies/goldfish-classroom-nointernet.xml
firewall-offline-cmd --info-policy goldfish-classroom-nointernet | grep -q "disable: yes"
# The block "LocalSend gesperrt": two firewalld
# policies (in, out), shipped disabled like the internet block.
for policy in goldfish-classroom-nolocalsend-in goldfish-classroom-nolocalsend-out; do
    install -D -m 0644 "$src/system/$policy.xml" "/usr/lib/firewalld/policies/$policy.xml"
    firewall-offline-cmd --info-policy "$policy" | grep -q "disable: yes"
done
command -v runuser flatpak > /dev/null
# Wake-on-LAN on the wired interfaces (magic packet), for "Einschalten".
install -D -m 0644 "$src/system/90-goldfish-classroom-wol.conf" \
    /usr/lib/NetworkManager/conf.d/90-goldfish-classroom-wol.conf
command -v ethtool ss firewall-cmd > /dev/null
# The blocks for removable storage and media devices (added on 19 Dec 2026,
# goldfish_classroom_devices.py): a polkit rule for udisks2's actions and a
# udev rule against the "uaccess" of MTP and PTP devices, both written below
# /run while the block is on. polkit reads /run/polkit-1/rules.d since
# version 124; the directory is there from the start, so that polkit
# watches it.
rpm -q udisks2 acl systemd-udev libmtp gvfs-mtp gvfs-gphoto2
command -v setfacl udevadm > /dev/null
test -e /usr/lib/udev/rules.d/70-uaccess.rules -a -e /usr/lib/udev/rules.d/73-seat-late.rules
grep -q 'RUN{builtin}+="uaccess"' /usr/lib/udev/rules.d/73-seat-late.rules
polkit_version=$(rpm -q --qf '%{VERSION}' polkit)
[ "${polkit_version%%.*}" -ge 124 ]
install -D -m 0644 "$src/system/goldfish-classroom-blocks.tmpfiles" /usr/lib/tmpfiles.d/goldfish-classroom-blocks.conf

# The pupil side: units, D-Bus policy, the system account and sshd's
# configuration for the connections of controlling devices.
for unit in goldfish-classroom-prepare.service goldfish-classroomd.service \
    goldfish-classroom-ssh.socket goldfish-classroom-ssh@.service \
    goldfish-classroom-power.socket goldfish-classroom-power@.service; do
    install -D -m 0644 "$src/system/$unit" "/usr/lib/systemd/system/$unit"
done
systemctl enable goldfish-classroom-prepare.service goldfish-classroomd.service goldfish-classroom-ssh.socket \
    goldfish-classroom-power.socket
install -D -m 0644 "$src/system/io.github.wi_wissen.GoldfishOS.Classroom.conf" \
    /usr/share/dbus-1/system.d/io.github.wi_wissen.GoldfishOS.Classroom.conf
install -D -m 0644 "$src/system/goldfish-classroom.sysusers" /usr/lib/sysusers.d/goldfish-classroom.conf
install -D -m 0644 "$src/system/goldfish-classroom.pam" /usr/lib/pam.d/goldfish-classroom
install -D -m 0644 "$src/system/sshd_config" /usr/share/goldfish-classroom/sshd_config
# sshd checks its configuration (with a throwaway host key: the device's
# own and its certificate are made at the first boot).
tmp=$(mktemp -d)
ssh-keygen -q -t ed25519 -N "" -f "$tmp/key"
sshd -t -f /usr/share/goldfish-classroom/sshd_config -o "HostKey $tmp/key"
rm -r "$tmp"

# The controlling side: the app's root helper is started with pkexec; the
# polkit rule decides whether a password is needed (teacher PC or not).
install -D -m 0644 "$src/system/io.github.wi_wissen.GoldfishOS.classroom.policy" \
    /usr/share/polkit-1/actions/io.github.wi_wissen.GoldfishOS.classroom.policy
install -D -m 0644 "$src/system/09-goldfish-classroom.rules" /usr/share/polkit-1/rules.d/09-goldfish-classroom.rules
install -D -m 0644 "$src/io.github.wi_wissen.GoldfishOS.Classroom.desktop" \
    /usr/share/applications/io.github.wi_wissen.GoldfishOS.Classroom.desktop
desktop-file-validate /usr/share/applications/io.github.wi_wissen.GoldfishOS.Classroom.desktop
# The window of "Bildschirm zeigen" on a pupil device: its name and icon.
install -D -m 0644 "$src/io.github.wi_wissen.GoldfishOS.ClassroomShow.desktop" \
    /usr/share/applications/io.github.wi_wissen.GoldfishOS.ClassroomShow.desktop
desktop-file-validate /usr/share/applications/io.github.wi_wissen.GoldfishOS.ClassroomShow.desktop
# The app's icon (an aquarium on a screen) and its symbolic variant, named
# after the app ID.
install -D -m 0644 "$src/icons/io.github.wi_wissen.GoldfishOS.Classroom.svg" \
    /usr/share/icons/hicolor/scalable/apps/io.github.wi_wissen.GoldfishOS.Classroom.svg
install -D -m 0644 "$src/icons/io.github.wi_wissen.GoldfishOS.Classroom-symbolic.svg" \
    /usr/share/icons/hicolor/symbolic/apps/io.github.wi_wissen.GoldfishOS.Classroom-symbolic.svg
# The signs ("Melden"), for the app and the extension.
install -m 0644 "$src"/icons/signs/*.svg /usr/share/icons/hicolor/symbolic/apps/
# The blocks' own icons (drives, USB stick, phone, struck through; the web filter), for the app and the extension.
install -m 0644 "$src"/icons/blocks/*.svg /usr/share/icons/hicolor/symbolic/apps/
gtk-update-icon-cache --force --quiet /usr/share/icons/hicolor

# The GNOME Shell extension: lock cover, the indicator ("Fernansicht
# aktiv", "Fernsteuerung aktiv", the blocks) and its menu "Melden". Shows
# nothing while goldfish-classroomd does not run.
rm -rf "$ext_dir"
install -d -m 0755 "$ext_dir"
install -m 0644 "$src"/extension/metadata.json "$src"/extension/extension.js "$src"/extension/controls.js "$src"/extension/teacher.js \
    "$src"/extension/stylesheet.css "$ext_dir/"
shell_major=$(rpm -q --queryformat '%{VERSION}' gnome-shell | cut -d . -f 1)
python3 - "$ext_dir/metadata.json" "$uuid" "$shell_major" <<'PY'
import json, sys
path, uuid, shell = sys.argv[1:]
meta = json.load(open(path))
if meta.get("uuid") != uuid:
    sys.exit(f"{path}: uuid is {meta.get('uuid')!r}, expected {uuid!r}")
if shell not in meta.get("shell-version", []):
    sys.exit(f"{uuid} supports GNOME Shell {meta.get('shell-version')}, not {shell}: "
             "check classroom/extension/extension.js against the new Shell (it wraps "
             "RemoteAccessApplet._sync and ScreenSharingIndicator._sync of "
             "js/ui/status/remoteAccess.js) and add the version.")
print(f"{uuid}: GNOME Shell {shell} supported")
PY

# Switched on for every account next to the other extensions (the list is
# locked for guest), in a file of its own read after the others.
python3 - "$uuid" <<'PY'
import glob, os, sys
from gi.repository import GLib
uuid = sys.argv[1]
value = None
for path in sorted(glob.glob("/etc/dconf/db/local.d/*")):
    if not os.path.isfile(path) or path.endswith("96-goldfish-classroom"):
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
with open("/etc/dconf/db/local.d/96-goldfish-classroom", "w", encoding="utf-8") as f:
    f.write("# Written by classroom/install.sh: the extensions of config/dconf/local.d/,\n"
            "# the other optional parts and the classroom management's lock cover.\n"
            "[org/gnome/shell]\n"
            f"enabled-extensions={GLib.Variant('as', extensions).print_(False)}\n")
print("enabled-extensions:", extensions)
PY
dconf update
test -s /etc/dconf/db/local
