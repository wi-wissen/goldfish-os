#!/usr/bin/python3
"""TEST ONLY (layout-checks.sh): the seating plan of the app Klassenraum
("Anordnen"). Prints "STEP <name> <JSON>" after each step: the app's test
state (GOLDFISH_CLASSROOM_TEST_STATE), whose "layout" has the overview's
cells in order ("" for a gap). Expects the devices r204-05 (published by
the caller), r204-07 (the container) and r204-09 (known, off).

    app-layout.py first
        seat       no plan: the tiles by seat number
        arranging  "Anordnen" on: 6 columns, a free row of gaps
        dropped    r204-07 dropped on the gap at cell 4
        keys       Alt+Down on r204-09, Alt+Left on r204-05 (no cell there)
        swapped    r204-05 dropped on r204-07's cell: they swap
        cols       4 columns: r204-05 (column 4) goes to the first free cell
        finished   "Fertig": the plan stays, without the free row
    app-layout.py second    (a new start of the app)
        restored   the plan from the helper
        late       r204-03 appears: the first free cell after the plan
        reset      "Nach Platznummer": seat order, the plan is forgotten
    app-layout.py narrow    (the window opened 360 px wide)
        narrow     icon buttons in the header, the window that narrow
        wideplan   arranged in 8 columns: the grid scrolls sideways (not cut
                   off); r204-07 dropped in the last column, then Alt+Left;
                   screenshot layout-narrow-plan.png

Run as root (no polkitd here), with a Wayland display, under a host name of
its own (unshare --uts).
"""

import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import time

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

loader = importlib.machinery.SourceFileLoader("app", "/usr/libexec/goldfish-classroom/goldfish-classroom")
spec = importlib.util.spec_from_loader("app", loader)
app = importlib.util.module_from_spec(spec)
loader.exec_module(app)

new_subprocess = Gio.Subprocess.new
Gio.Subprocess.new = lambda argv, flags: new_subprocess([a for a in argv if a != "pkexec"], flags)
# This device is a pupil device: the school key opens with the admin password.
app.ClassroomWindow.ask_password = lambda window, message="": window.start_link(os.environ["ADMIN_PASSWORD"])
STATE = os.environ["GOLDFISH_CLASSROOM_TEST_STATE"]
MODE = sys.argv[1]
LAYOUTS = "/var/lib/goldfish-classroom/layouts.json"


def stored():
    try:
        with open(LAYOUTS, encoding="utf-8") as f:
            return json.load(f)["rooms"].get("r204")
    except (OSError, ValueError, KeyError):
        return None


def activate(application):
    window = app.ClassroomWindow(application, 0)
    if MODE == "narrow":
        window.set_default_size(360, 700)
    window.present()

    def report(name, **probe):
        window.write_test_state()
        with open(STATE, encoding="utf-8") as f:
            state = json.load(f)
        state["probe"] = {"stored": stored(), **probe}
        print(f"STEP {name} {json.dumps(state)}", flush=True)

    def command(*lines):
        with open(STATE + ".cmd", "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        window.test_commands()

    def wait(condition, seconds):
        start = time.monotonic()
        while time.monotonic() - start < seconds:
            try:
                if condition():
                    return
            except Exception:   # noqa: BLE001 (a test: the device may not be there yet)
                pass
            yield

    def have(*names):
        return all(name in window.devices for name in names)

    def settle():
        yield from wait(lambda: False, 1)

    def first():
        yield from wait(lambda: have("r204-05", "r204-07", "r204-09") and window.layouts is not None, 20)
        yield from settle()
        report("seat")
        command("arrange on")
        yield from settle()
        report("arranging")
        command("move r204-07 4")
        yield from wait(lambda: stored() is not None, 5)
        report("dropped")
        command("key r204-09 down", "key r204-05 left")
        yield from settle()
        report("keys")
        command("move r204-05 4")
        yield from settle()
        report("swapped")
        command("cols 4")
        yield from settle()
        report("cols")
        command("arrange off")
        yield from settle()
        report("finished")

    def second():
        yield from wait(lambda: have("r204-05", "r204-07", "r204-09"), 20)
        yield from settle()
        report("restored")
        late = subprocess.Popen(["avahi-publish-service", "r204-03", "_goldfish-classroom._tcp", "47100", "v=1",
                                 "room=r204", "seat=03", "boot=000000000000"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        yield from wait(lambda: have("r204-03"), 15)
        yield from settle()
        report("late")
        command("arrange on")
        yield from settle()
        command("reset", "arrange off")
        yield from wait(lambda: stored() is None, 5)
        report("reset")
        late.terminate()

    def narrow():
        yield from wait(lambda: have("r204-05", "r204-07", "r204-09"), 20)
        yield from settle()
        report("narrow")
        command("arrange on", "cols 8")
        yield from settle()
        command("move r204-07 7")          # the last column, off screen
        yield from settle()
        command("key r204-07 left")
        yield from settle()
        report("wideplan")
        shot = Gtk.WidgetPaintable.new(window)
        snapshot = Gtk.Snapshot()
        shot.snapshot(snapshot, window.get_width(), window.get_height())
        texture = window.get_native().get_renderer().render_texture(snapshot.to_node(), None)
        texture.save_to_png("/out/layout-narrow-plan.png")
        command("reset", "arrange off")
        yield from wait(lambda: stored() is None, 5)

    runner = {"first": first, "second": second, "narrow": narrow}[MODE]()

    def tick():
        try:
            next(runner)
        except StopIteration:
            application.quit()
            return False
        return True

    GLib.timeout_add(250, tick)


application = Adw.Application(application_id="io.github.wi_wissen.GoldfishOS.ClassroomTest4",
                              flags=Gio.ApplicationFlags.NON_UNIQUE)
application.connect("activate", activate)
sys.exit(application.run([]))
