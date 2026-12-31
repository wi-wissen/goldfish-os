#!/usr/bin/python3
"""TEST ONLY (container-test.sh): runs the app Klassenraum's window against
the devices Avahi finds and prints what it holds after a while, as JSON:
{"room", "rooms", "devices": {name: {"connection", "mark", "locked", "picture"}}}.

    app-headless.py SECONDS [JOIN-NAME ROOM SEAT]

With JOIN-NAME, a device of that name is announced (avahi-publish-service)
after a third of the time, to see how a device that joins later is shown.
With SWITCH_ROOM=ROOM in the environment, the room selector is set to ROOM
after two thirds of the time. With OPEN_VIEW=NAME, the large view of NAME is
opened after a third of the time (and the report has "view"); with
VIEW_MODE=control it is switched to "Steuern" a second later, and with
TYPE=TEXT the app gets TEXT as key presses (lower-case letters but y and z,
by their keycodes) and a left click in the middle of the picture 4 seconds later.
The container has no polkitd, so the root helper runs without pkexec; run
this as root. The window needs a Wayland display (WAYLAND_DISPLAY).
"""

import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys

from gi.repository import Adw, Gio, GLib

loader = importlib.machinery.SourceFileLoader("app", "/usr/libexec/goldfish-classroom/goldfish-classroom")
spec = importlib.util.spec_from_loader("app", loader)
app = importlib.util.module_from_spec(spec)
loader.exec_module(app)

new_subprocess = Gio.Subprocess.new
Gio.Subprocess.new = lambda argv, flags: new_subprocess([a for a in argv if a != "pkexec"], flags)
# This device is a pupil device: the school key opens with the admin password.
app.ClassroomWindow.ask_password = lambda window, message="": window.start_link(os.environ["ADMIN_PASSWORD"])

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

    def switch():
        window.room_select.set_selected(window.rooms.index(os.environ["SWITCH_ROOM"]))
        return False

    def open_view():
        device = window.devices.get(os.environ["OPEN_VIEW"])
        if device:
            window.open_device(device)
            if os.environ.get("VIEW_MODE") == "control":
                GLib.timeout_add(1000, control)
        return False

    def control():
        window.mode_toggle.set_active_name("control")
        if os.environ.get("TYPE"):
            GLib.timeout_add(4000, type_text)
        return False

    def type_text():
        # Evdev keycodes of the letters that US and German layouts share
        # (not y and z); the app gets them + 8, as on Wayland.
        codes = dict(zip("qwertuiopasdfghjklxcvbnm", (16, 17, 18, 19, 20, 22, 23, 24, 25, 30, 31, 32,
                                                       33, 34, 35, 36, 37, 38, 45, 46, 47, 48, 49, 50)))
        for ch in os.environ["TYPE"]:
            window.on_key(True, ord(ch), codes[ch] + 8)
            window.on_key(False, ord(ch), codes[ch] + 8)
        picture = window.live_picture
        x, y = window.to_screen(picture.get_width() / 2, picture.get_height() / 2)
        window.view.pointer(x, y, mask=1)
        window.view.pointer(x, y, mask=0)
        return False

    def report():
        devices = {name: {"connection": d.connection, "mark": d.mark, "locked": d.locked,
                          "picture": d.texture is not None}
                   for name, d in window.devices.items()}
        result = {"room": window.room, "rooms": window.rooms, "devices": devices}
        if os.environ.get("OPEN_VIEW"):
            window.write_test_state()
            with open(os.environ["GOLDFISH_CLASSROOM_TEST_STATE"], encoding="utf-8") as f:
                result["view"] = json.load(f).get("view")
        print(json.dumps(result), flush=True)
        for process in joined:
            process.terminate()
        application.quit()
        return False

    if join:
        GLib.timeout_add(int(seconds * 1000 / 3), announce)
    if os.environ.get("OPEN_VIEW"):
        GLib.timeout_add(int(seconds * 1000 / 3), open_view)
    if os.environ.get("SWITCH_ROOM"):
        GLib.timeout_add(int(seconds * 2000 / 3), switch)
    GLib.timeout_add(int(seconds * 1000), report)


application = Adw.Application(application_id="io.github.wi_wissen.GoldfishOS.ClassroomTest",
                              flags=Gio.ApplicationFlags.NON_UNIQUE)
application.connect("activate", activate)
application.run([])
