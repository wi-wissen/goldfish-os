#!/usr/bin/python3
"""TEST ONLY (container-test.sh): runs the app Klassenraum's window against
the devices Avahi finds and prints what it holds after a while, as JSON:
{name: {"connection", "mark", "locked", "picture"}}.

    app-headless.py SECONDS [JOIN-NAME ROOM SEAT]

With JOIN-NAME, a device of that name is announced (avahi-publish-service)
after a third of the time, to see how a device that joins later is shown.
The container has no polkitd, so the root helper runs without pkexec; run
this as root. The window needs a Wayland display (WAYLAND_DISPLAY).
"""

import importlib.machinery
import importlib.util
import json
import subprocess
import sys

from gi.repository import Adw, Gio, GLib

loader = importlib.machinery.SourceFileLoader("app", "/usr/libexec/goldfish-classroom/goldfish-classroom")
spec = importlib.util.spec_from_loader("app", loader)
app = importlib.util.module_from_spec(spec)
loader.exec_module(app)

new_subprocess = Gio.Subprocess.new
Gio.Subprocess.new = lambda argv, flags: new_subprocess([a for a in argv if a != "pkexec"], flags)

seconds = float(sys.argv[1])
join = sys.argv[2:5]
joined = []


def activate(application):
    window = app.ClassroomWindow(application, 0)
    window.present()

    def announce():
        name, room, seat = join
        joined.append(subprocess.Popen(["avahi-publish-service", name, "_goldfish-classroom._tcp", "47100",
                                        "v=1", f"room={room}", f"seat={seat}", "boot=000000000000"]))
        return False

    def report():
        print(json.dumps({name: {"connection": d.connection, "mark": d.mark, "locked": d.locked,
                                 "picture": d.texture is not None}
                          for name, d in window.devices.items()}), flush=True)
        for process in joined:
            process.terminate()
        application.quit()
        return False

    if join:
        GLib.timeout_add(int(seconds * 1000 / 3), announce)
    GLib.timeout_add(int(seconds * 1000), report)


application = Adw.Application(application_id="io.github.wi_wissen.GoldfishOS.ClassroomTest",
                              flags=Gio.ApplicationFlags.NON_UNIQUE)
application.connect("activate", activate)
application.run([])
