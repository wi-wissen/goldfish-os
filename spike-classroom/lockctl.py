#!/usr/bin/python3
# Classroom spike: calls the lock extension on the session bus.
#   lockctl.py lock [MESSAGE] | unlock | probe
# Prints the answer (probe: the JSON, pretty-printed).
import json
import sys

from gi.repository import Gio, GLib

bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
cmd = sys.argv[1]
method, params, rtype = {
    "lock": ("Lock", GLib.Variant("(s)", (sys.argv[2] if len(sys.argv) > 2 else "",)), None),
    "unlock": ("Unlock", None, "(b)"),
    "probe": ("Probe", None, "(s)"),
}[cmd]
try:
    r = bus.call_sync("org.goldfish.SpikeLock", "/org/goldfish/SpikeLock", "org.goldfish.SpikeLock",
                      method, params, GLib.VariantType(rtype) if rtype else None,
                      Gio.DBusCallFlags.NONE, 5000, None)
except GLib.Error as e:
    print(json.dumps({"error": e.message}))
    sys.exit(1)
if cmd == "probe":
    print(json.dumps(json.loads(r.unpack()[0]), indent=1))
elif cmd == "unlock":
    print(json.dumps({"unlock_accepted": r.unpack()[0]}))
else:
    print(json.dumps({"lock": "sent"}))
