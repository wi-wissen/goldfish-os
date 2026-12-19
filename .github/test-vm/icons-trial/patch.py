"""Copies Device setup and the app Schulserver to /tmp with the sidebar icons
of one trial set: patch.py SET DEVICE NETWORK APPS DESKTOP ROOMS NETDRIVES SERVER GERAETE"""
import re
import sys

name, *icons = sys.argv[1:]
pages = dict(zip(("device", "network", "apps", "desktop", "rooms", "netdrives", "server"), icons))
s = open("/usr/bin/goldfish-device-setup").read()
for page, icon in pages.items():
    s, n = re.subn(r'"[\w-]+"(, self\.%s_page\(\))' % page, '"%s"\\1' % icon, s)
    assert n == 1, page
open(f"/tmp/gf-device-setup-{name}", "w").write(s)
a = open("/usr/libexec/goldfish-server/goldfish-server-app").read()
a, n = re.subn(r'box\.append\(Gtk\.Image\(icon_name="computer-symbolic"\)\)',
               'box.append(Gtk.Image(icon_name="%s"))' % icons[7], a)
assert n == 1
open(f"/tmp/gf-server-app-{name}", "w").write(a)
