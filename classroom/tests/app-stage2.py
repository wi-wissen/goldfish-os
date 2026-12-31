#!/usr/bin/python3
"""TEST ONLY (stage2-checks.sh): the app Klassenraum against the device of
the container (r204-07) and a device it knows from before (r204-09, off).
Goes through stage 2 step by step and prints after each step
"STEP <name> <test state as JSON>" (GOLDFISH_CLASSROOM_TEST_STATE):

    absent    r204-09 has a tile and can be switched on; it is switched on
    blocked   the room's switches Internet and Laufwerke are on
    rejoined  the device's service was restarted without the block (as
              after a restart of the device): the app has blocked it again
    sign      guest raised the sign "Frage"
    cleared   the app removed the sign and switched both switches off;
              then "Alle ausschalten", confirmed

Run as root (no polkitd here: the helper runs without pkexec), with a
Wayland display, under a host name of its own (unshare --uts).
"""

import importlib.machinery
import importlib.util
import os
import subprocess
import sys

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
STATE = os.environ["GOLDFISH_CLASSROOM_TEST_STATE"]
SCHULE = ["runuser", "-u", "guest", "--", "env", "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus"]
BUS = ["io.github.wi_wissen.GoldfishOS.Classroom", "/io/github/wi_wissen/GoldfishOS/Classroom",
       "io.github.wi_wissen.GoldfishOS.Classroom1"]


def activate(application):
    window = app.ClassroomWindow(application, 0)
    window.present()
    controls = window.controls

    def report(name):
        window.write_test_state()
        with open(STATE, encoding="utf-8") as f:
            print(f"STEP {name} {f.read()}", flush=True)

    def device(name):
        return window.devices.get(name)

    def absent():
        report("absent")
        if device("r204-09"):
            controls.wake([device("r204-09")])

    def block():
        controls.switches["internet"].set_active(True)
        controls.switches["drives"].set_active(True)

    def restart_service():
        report("blocked")
        # As after a restart of the device: the block is gone, the service
        # starts again (in the container's own host name namespace).
        subprocess.run(["firewall-cmd", "-q", "--policy", "goldfish-classroom-nointernet", "--add-disable"])
        subprocess.run(["pkill", "-f", "goldfish-classroomd"])
        subprocess.Popen(["nsenter", "-t", "1", "-u", "sh", "-c",
                          "exec /usr/libexec/goldfish-classroom/goldfish-classroomd >> /out/daemon.log 2>&1"])

    def raise_sign():
        report("rejoined")
        subprocess.run(SCHULE + ["busctl", "call", *BUS, "SetSign", "s", "question"])

    def clear():
        report("sign")
        controls.clear_signs([device("r204-07")])
        controls.switches["internet"].set_active(False)
        controls.switches["drives"].set_active(False)

    def power_off():
        report("cleared")
        controls.power(list(window.devices.values()), "poweroff", True)
        dialog = getattr(controls, "dialog", None)
        if dialog:
            dialog.emit("response", "poweroff")

    for seconds, step in ((7, absent), (9, block), (14, restart_service), (30, raise_sign), (34, clear),
                          (39, power_off), (42, application.quit)):
        GLib.timeout_add(seconds * 1000, lambda s=step: s() and False)


application = Adw.Application(application_id="io.github.wi_wissen.GoldfishOS.ClassroomTest2",
                              flags=Gio.ApplicationFlags.NON_UNIQUE)
application.connect("activate", activate)
sys.exit(application.run([]))
