#!/usr/bin/python3
"""TEST ONLY (shortcuts-checks.sh): Klassenraum in "Steuern" and GNOME
Shell's question whether the app may take the keyboard shortcuts. Runs the
app under its own application ID (so its window is matched to its desktop
file, as on the device), opens r204-07 in "Steuern" and asks for the
shortcuts as a click into the picture does. Prints "STEP <name> <JSON>"
with the shell probe's state ("dialogs", "windows"):

    app-shortcuts.py ALLOW without   the permission removed from guest's
               store: the question comes (the check of the check); closed
    app-shortcuts.py ALLOW with      a new window, after ALLOW
               (goldfish-allow-shortcuts): no question

Run as root, with a Wayland display, under a host name of its own.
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
from gi.repository import Adw, Gio, GLib  # noqa: E402

loader = importlib.machinery.SourceFileLoader("app", "/usr/libexec/goldfish-classroom/goldfish-classroom")
spec = importlib.util.spec_from_loader("app", loader)
app = importlib.util.module_from_spec(spec)
loader.exec_module(app)

new_subprocess = Gio.Subprocess.new
Gio.Subprocess.new = lambda argv, flags: new_subprocess([a for a in argv if a != "pkexec"], flags)
# This device is a pupil device: the school key opens with the admin password.
app.ClassroomWindow.ask_password = lambda window, message="": window.start_link(os.environ["ADMIN_PASSWORD"])
NAME = "r204-07"
PROBE = "/tmp/goldfish-shell-probe.json"
CLOSE = "/tmp/goldfish-shell-probe-close-dialogs"
SCHULE = ["runuser", "-u", "guest", "--", "env", "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus"]
ALLOW, MODE = sys.argv[1], sys.argv[2]


def store():
    return subprocess.run(SCHULE + ["gdbus", "call", "--session", "--dest", "org.freedesktop.impl.portal.PermissionStore",
                                    "--object-path", "/org/freedesktop/impl/portal/PermissionStore", "--method",
                                    "org.freedesktop.impl.portal.PermissionStore.Lookup", "gnome",
                                    "shortcuts-inhibitor"], capture_output=True, text=True).stdout.strip()


def probe():
    try:
        with open(PROBE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def activate(application):
    window = app.ClassroomWindow(application, 0)
    window.present()

    def wait(condition, seconds):
        start = time.monotonic()
        while time.monotonic() - start < seconds and not condition():
            yield

    def control():
        device = window.devices[NAME]
        window.open_device(device, "control")
        yield from wait(lambda: window.view and window.view.client.updates > 0, 15)
        window.present()
        yield from wait(lambda: False, 1)
        window.inhibit_system_shortcuts()   # as a click into the picture
        yield from wait(lambda: probe().get("dialogs"), 6)
        yield from wait(lambda: False, 1)

    def report(name):
        p = probe()
        state = {"dialogs": p.get("dialogs"), "windows": [w for w in p.get("windows", [])
                                                          if "lassenraum" in (w["title"] or "")
                                                          or "Classroom" in (w["title"] or "")],
                 "store": store(), "control": window.view is not None and window.view.mode == "control"}
        print(f"STEP {name} {json.dumps(state)}", flush=True)

    def steps():
        yield from wait(lambda: NAME in window.devices and window.devices[NAME].connection == "connected", 20)
        if MODE == "without":
            subprocess.run(SCHULE + ["gdbus", "call", "--session", "--dest",
                                     "org.freedesktop.impl.portal.PermissionStore", "--object-path",
                                     "/org/freedesktop/impl/portal/PermissionStore", "--method",
                                     "org.freedesktop.impl.portal.PermissionStore.Delete", "gnome",
                                     "shortcuts-inhibitor"], capture_output=True)
        if MODE == "with":
            subprocess.run(SCHULE + [ALLOW], capture_output=True)
        yield from control()
        report(MODE)
        open(CLOSE, "w").close()
        yield from wait(lambda: not probe().get("dialogs"), 5)
        os.remove(CLOSE)
        window.restore_system_shortcuts()
        window.navigation.pop()
        yield from wait(lambda: False, 2)
        application.quit()

    runner = steps()

    def tick():
        try:
            next(runner)
        except StopIteration:
            return False
        return True

    GLib.timeout_add(250, tick)


# As main() does: the Wayland app ID is the program name.
GLib.set_prgname(app.APP_ID)
application = Adw.Application(application_id=app.APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
application.connect("activate", activate)
sys.exit(application.run([]))
