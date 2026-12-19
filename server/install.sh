#!/usr/bin/env bash
# Installs the school server (server and device side) into the image.
# Called by build/87-server.sh.
#
# Everything of this optional part lives in server/. To build an image
# without it, delete server/, build/87-server.sh, the line
# "COPY server /server" in the Containerfile and the school server rules
# (port 47110) in system/usr/lib/firewalld/zones/goldfish.xml. With it in
# the image, nothing of the server side runs or shows on a device without
# the role: no service, no port, no announcement, no app in the menu; the
# device side only pairs with and reports to the school's server.
#
#   install.sh [SOURCE-DIR]    (default: the directory of this script)
set -euo pipefail

src=${1:-$(cd "$(dirname "$0")" && pwd)}
libexec=/usr/libexec/goldfish-server

# What it uses is part of Fedora Silverblue: Python with ssl and ctypes,
# OpenSSL (the certificate), libxcrypt (checking the admin password), Avahi
# and its tools (announcing and finding the server), nss-mdns (.local
# names), GTK 4 and libadwaita, polkit.
rpm -q python3 openssl libxcrypt avahi avahi-tools nss-mdns python3-gobject gtk4 libadwaita polkit iproute

install -d -m 0755 "$libexec"
for program in goldfish-server goldfish-server-client goldfish-server-admin goldfish-server-app; do
    install -m 0755 "$src/$program" "$libexec/$program"
    python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$libexec/$program"
done
install -D -m 0644 "$src/goldfish_server.py" /usr/lib/goldfish/goldfish_server.py
python3 -c 'import sys; sys.path.insert(0, "/usr/lib/goldfish"); import goldfish_server'
# libcrypt for the admin password check (yescrypt hashes of /etc/shadow).
python3 -c 'import ctypes, ctypes.util; c = ctypes.CDLL(ctypes.util.find_library("crypt"))
c.crypt.restype = c.crypt_gensalt.restype = ctypes.c_char_p
c.crypt_gensalt.argtypes = [ctypes.c_char_p, ctypes.c_ulong, ctypes.c_char_p, ctypes.c_int]
h = c.crypt(b"x", c.crypt_gensalt(b"$y$", 0, None, 0))
assert h.startswith(b"$y$") and c.crypt(b"x", h) == h'

for unit in goldfish-server.service goldfish-server-client.service; do
    install -D -m 0644 "$src/system/$unit" "/usr/lib/systemd/system/$unit"
done
systemctl enable goldfish-server.service goldfish-server-client.service
# Pairing and the report at every update check: after the check after boot
# and after every download run ("Update now", "Check for updates now").
for unit in goldfish-update-check.service goldfish-update.service; do
    install -D -m 0644 "$src/system/50-goldfish-server-report.conf" \
        "/usr/lib/systemd/system/${unit}.d/50-goldfish-server-report.conf"
done

# The app: polkit action for its root helper, menu entry, icon.
install -D -m 0644 "$src/system/io.github.wi_wissen.GoldfishOS.server.policy" \
    /usr/share/polkit-1/actions/io.github.wi_wissen.GoldfishOS.server.policy
install -D -m 0644 "$src/system/09-goldfish-server.rules" /usr/share/polkit-1/rules.d/09-goldfish-server.rules
install -D -m 0644 "$src/io.github.wi_wissen.GoldfishOS.Server.desktop" \
    /usr/share/applications/io.github.wi_wissen.GoldfishOS.Server.desktop
desktop-file-validate /usr/share/applications/io.github.wi_wissen.GoldfishOS.Server.desktop
install -D -m 0644 "$src/icons/io.github.wi_wissen.GoldfishOS.Server.svg" \
    /usr/share/icons/hicolor/scalable/apps/io.github.wi_wissen.GoldfishOS.Server.svg
install -D -m 0644 "$src/icons/io.github.wi_wissen.GoldfishOS.Server-symbolic.svg" \
    /usr/share/icons/hicolor/symbolic/apps/io.github.wi_wissen.GoldfishOS.Server-symbolic.svg
gtk-update-icon-cache --force --quiet /usr/share/icons/hicolor
# Avahi reads the announcement from here while the server runs.
install -d -m 0755 /etc/avahi/services
