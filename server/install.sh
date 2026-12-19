#!/usr/bin/env bash
# Installs the school server (server and device side) into the image.
# Called by build/87-server.sh.
#
# Everything of this optional part lives in server/. To build an image
# without it, delete server/, build/87-server.sh, the line
# "COPY server /server" in the Containerfile and the school server rules
# (ports 47110-47111) in system/usr/lib/firewalld/zones/goldfish.xml. With it in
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
# The cache role also needs Podman (its containers), ca-certificates
# (update-ca-trust on the devices) and flatpak.
rpm -q python3 openssl libxcrypt avahi avahi-tools nss-mdns python3-gobject gtk4 libadwaita polkit iproute \
    podman ca-certificates flatpak

install -d -m 0755 "$libexec"
for program in goldfish-server goldfish-server-client goldfish-server-admin goldfish-server-app goldfish-cache-client; do
    install -m 0755 "$src/$program" "$libexec/$program"
    python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$libexec/$program"
done
install -D -m 0644 "$src/goldfish_server.py" /usr/lib/goldfish/goldfish_server.py
install -D -m 0644 "$src/goldfish_cache.py" /usr/lib/goldfish/goldfish_cache.py
python3 -c 'import sys; sys.path.insert(0, "/usr/lib/goldfish"); import goldfish_server, goldfish_cache'
# libcrypt for the admin password check (yescrypt hashes of /etc/shadow).
python3 -c 'import ctypes, ctypes.util; c = ctypes.CDLL(ctypes.util.find_library("crypt"))
c.crypt.restype = c.crypt_gensalt.restype = ctypes.c_char_p
c.crypt_gensalt.argtypes = [ctypes.c_char_p, ctypes.c_ulong, ctypes.c_char_p, ctypes.c_int]
h = c.crypt(b"x", c.crypt_gensalt(b"$y$", 0, None, 0))
assert h.startswith(b"$y$") and c.crypt(b"x", h) == h'

for unit in goldfish-server.service goldfish-server-client.service goldfish-cache-client.service; do
    install -D -m 0644 "$src/system/$unit" "/usr/lib/systemd/system/$unit"
done
systemctl enable goldfish-server.service goldfish-server-client.service goldfish-cache-client.service
# Pairing and the report at every update check: after the check after boot
# and after every download run ("Update now", "Check for updates now").
for unit in goldfish-update-check.service goldfish-update.service; do
    install -D -m 0644 "$src/system/50-goldfish-server-report.conf" \
        "/usr/lib/systemd/system/${unit}.d/50-goldfish-server-report.conf"
done

# The caches: before every update check and download the list of caches
# is brought up to date (the mirrors bootc tries).
for unit in goldfish-update-check.service goldfish-update.service; do
    install -D -m 0644 "$src/system/40-goldfish-cache.conf" \
        "/usr/lib/systemd/system/${unit}.d/40-goldfish-cache.conf"
done
# The cache role's containers: quadlet units with the images pinned in
# containers.lock (never enabled; goldfish-server starts them when the role
# is switched on, which pulls their images), and their configuration.
lock_value() {
    local value
    value=$(sed -n "s/^$1=//p" "$src/containers.lock")
    [[ "$value" =~ ^[a-z0-9./-]+(:[A-Za-z0-9._-]+)?@sha256:[0-9a-f]{64}$ ]] || {
        echo "containers.lock: no pinned image for $1" >&2
        exit 1
    }
    printf '%s' "$value"
}
install -d -m 0755 /usr/share/containers/systemd
for name in zot nginx; do
    sed "s|@IMAGE@|$(lock_value "$name")|" "$src/cache/goldfish-cache-$name.container" \
        > "/usr/share/containers/systemd/goldfish-cache-$name.container"
done
install -D -m 0644 "$src/cache/nginx.conf" /usr/share/goldfish-server/cache/nginx.conf
install -D -m 0644 "$src/cache/zot.json" /usr/share/goldfish-server/cache/zot.json
install -m 0644 "$src/containers.lock" /usr/share/goldfish-server/containers.lock
python3 -c 'import json, sys; json.load(open(sys.argv[1]))' /usr/share/goldfish-server/cache/zot.json
# The quadlet generator must accept both units.
QUADLET_UNIT_DIRS=/usr/share/containers/systemd /usr/libexec/podman/quadlet -dryrun > /dev/null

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
