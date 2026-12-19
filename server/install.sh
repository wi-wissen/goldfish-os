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
# Accounts and folders (stage S4): Samba runs in a container (podman,
# quadlet), the NT hash for it comes from OpenSSL's legacy provider (MD4),
# util-linux's nsenter switches the container's /data to read-only.
rpm -q podman util-linux-core
printf '%s' password | iconv -t UTF-16LE | openssl dgst -md4 -provider legacy -provider default -r |
    grep -q '^8846f7eaee8fb117ad06bdd830b7586c '

install -d -m 0755 "$libexec"
for program in goldfish-server goldfish-server-client goldfish-server-admin goldfish-server-app \
    goldfish-server-session; do
    install -m 0755 "$src/$program" "$libexec/$program"
    python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$libexec/$program"
done
for module in goldfish_server goldfish_accounts goldfish_server_accounts goldfish_server_ui; do
    install -D -m 0644 "$src/$module.py" "/usr/lib/goldfish/$module.py"
    python3 -c 'import importlib, sys; sys.path.insert(0, "/usr/lib/goldfish"); importlib.import_module(sys.argv[1])' "$module"
done
# The teacher permission and power (stage S5) build on the classroom
# management (classroom/, installed before by build/86-classroom.sh); an
# image without it has neither.
if [ -f /usr/lib/goldfish/goldfish_classroom.py ]; then
    install -D -m 0644 "$src/goldfish_server_classroom.py" /usr/lib/goldfish/goldfish_server_classroom.py
    python3 -c 'import sys; sys.path.insert(0, "/usr/lib/goldfish"); import goldfish_server_classroom'
    # The rule of a signed-in Lehrer:in lies in /run/polkit-1/rules.d,
    # which polkitd reads since version 124.
    polkit_version=$(rpm -q --queryformat '%{VERSION}' polkit)
    [ "${polkit_version%%.*}" -ge 124 ] || {
        echo "polkit ${polkit_version} does not read /run/polkit-1/rules.d (needs 124 or later)" >&2
        exit 1
    }
    # ssh-keygen signs certificates with a validity until a time (-V).
    tmp=$(mktemp -d)
    ssh-keygen -q -t ed25519 -N "" -f "$tmp/ca"
    ssh-keygen -q -t ed25519 -N "" -f "$tmp/user"
    ssh-keygen -q -s "$tmp/ca" -I test -n goldfish-classroom -V "-5m:$(date -d tomorrow +%Y%m%d)000000" "$tmp/user.pub"
    ssh-keygen -L -f "$tmp/user-cert.pub" | grep -q "goldfish-classroom"
    rm -r "$tmp"
    for unit in goldfish-server-classroom-expire.service goldfish-server-classroom-expire.timer; do
        install -D -m 0644 "$src/system/$unit" "/usr/lib/systemd/system/$unit"
    done
    systemctl enable goldfish-server-classroom-expire.timer
    install -D -m 0644 "$src/system/goldfish-server-classroom.tmpfiles" /usr/lib/tmpfiles.d/goldfish-server-classroom.conf
fi
# The first passwords: one German noun each, from the list in server/words/
# (its licence is in server/words/LICENSE.md).
install -D -m 0644 "$src/words/nouns-de.txt" /usr/share/goldfish-server/nouns-de.txt
test "$(grep -c -E '^[A-Z][a-z]{3,7}$' /usr/share/goldfish-server/nouns-de.txt)" -ge 1000
# libcrypt for the admin password check (yescrypt hashes of /etc/shadow).
# shellcheck disable=SC2016 # Python code, not shell
python3 -c 'import ctypes, ctypes.util; c = ctypes.CDLL(ctypes.util.find_library("crypt"))
c.crypt.restype = c.crypt_gensalt.restype = ctypes.c_char_p
c.crypt_gensalt.argtypes = [ctypes.c_char_p, ctypes.c_ulong, ctypes.c_char_p, ctypes.c_int]
h = c.crypt(b"x", c.crypt_gensalt(b"$y$", 0, None, 0))
assert h.startswith(b"$y$") and c.crypt(b"x", h) == h'

for unit in goldfish-server.service goldfish-server-client.service goldfish-server-session.socket \
    goldfish-server-session@.service; do
    install -D -m 0644 "$src/system/$unit" "/usr/lib/systemd/system/$unit"
done
systemctl enable goldfish-server.service goldfish-server-client.service goldfish-server-session.socket
# The containers of the server's functions, as quadlet units; each image
# exactly as pinned in containers.lock. Pulled only when the function is
# switched on (goldfish-server starts the unit).
while read -r unit image; do
    case "$unit" in "" | "#"*) continue ;; esac
    grep -qx "Image=$image" "$src/system/$unit" || {
        echo "$unit does not use the image pinned in containers.lock ($image)" >&2
        exit 1
    }
    install -D -m 0644 "$src/system/$unit" "/usr/share/containers/systemd/$unit"
done < "$src/containers.lock"
test -x /usr/lib/systemd/system-generators/podman-system-generator
/usr/lib/systemd/system-generators/podman-system-generator --dryrun > /dev/null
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
