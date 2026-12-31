#!/usr/bin/python3
"""TEST ONLY (outage-checks.sh): short hard power offs of r204-07, well
inside the two minutes of Avahi's cached address, as the teacher PC sees
them. Each case: TCP on port 47100 dropped (a half-open connection),
goldfish-classroomd killed (SIGKILL, no goodbye), back after OFF seconds.
Avahi reports nothing new for r204-07 throughout (its PTR record is still
cached, so a returning device is no ItemNew); what resolving does while the
device is off differs by case:

    cached     resolving returns the old record (the cache has not expired;
               here, without that, Avahi would forget the killed daemon's
               service at once)
    expired    resolving fails from EXPIRE seconds after the power off until
               the device is back (the address record, 120 s, expired);
               the old record before
    newip      resolving returns an old address (192.0.2.77) until the
               device is back with its new one
    renamed    while it is off, another responder holds its service name (as
               if its old announcement were still defended); the returning
               device finds its name taken and must keep it (the name is the
               one in its host certificate) and announce once it is free:
               the other responder ends 15 s after the return, "back" counts
               from then

Prints "STEP <case> <JSON>" with {"back": seconds after its return until
connected again, or null}. Works with the app of any version (it only
wraps Discovery.on_signal and Discovery.resolve). Run as root, with a
Wayland display, under a host name of its own (unshare --uts).
"""

import importlib.machinery
import importlib.util
import inspect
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
DAEMON = "/usr/libexec/goldfish-classroom/goldfish-classroomd"
OFF = int(os.environ.get("OUTAGE_OFF", "45"))
EXPIRE = int(os.environ.get("OUTAGE_EXPIRE", "25"))
CASES = sys.argv[1:] or ["cached", "expired", "newip", "renamed"]

held = {"events": False, "mode": None, "record": None}
on_signal = app.Discovery.on_signal
resolve = app.Discovery.resolve
takes_failed = "failed" in inspect.signature(resolve).parameters


def held_on_signal(self, connection, sender, path, interface, member, parameters):
    if held["events"] and member in ("ItemNew", "ItemRemove") and parameters.unpack()[2] == NAME:
        return
    on_signal(self, connection, sender, path, interface, member, parameters)


def held_resolve(self, name, domain="local", failed=None):
    if name == NAME and held["mode"] == "fail":
        if failed:
            GLib.timeout_add(500, lambda: failed() and False)
        return
    if name == NAME and held["mode"] in ("cached", "oldip"):
        # Avahi's cache: the record from before the power off.
        address, port, txt = held["record"]
        if held["mode"] == "oldip":
            address = "192.0.2.77"
        GLib.idle_add(lambda: self.found(name, dict(txt), address, port) and False)
        return
    if takes_failed:
        resolve(self, name, domain, failed)
    else:
        resolve(self, name, domain)


app.Discovery.on_signal = held_on_signal
app.Discovery.resolve = held_resolve


def nft(rule_on):
    if rule_on:
        subprocess.run(["nft", "add table inet gfoutage"], check=False)
        subprocess.run(["nft", "add chain inet gfoutage input { type filter hook input priority -10 ; }"],
                       check=False)
        subprocess.run(["nft", "add rule inet gfoutage input tcp dport 47100 drop"], check=False)
        subprocess.run(["nft", "add rule inet gfoutage input tcp sport 47100 drop"], check=False)
    else:
        subprocess.run(["nft", "delete table inet gfoutage"], check=False)


def start_daemon():
    subprocess.Popen(["nsenter", "-t", "1", "-u", "sh", "-c", f"exec {DAEMON} >> /out/daemon.log 2>&1"])


def activate(application):
    window = app.ClassroomWindow(application, 0)
    window.present()

    def connected():
        device = window.devices.get(NAME)
        return device is not None and device.connection == "connected"

    def wait(condition, seconds):
        start = time.monotonic()
        while time.monotonic() - start < seconds:
            if condition():
                return round(time.monotonic() - start, 1)
            yield
        return None

    def steps():
        start = yield from wait(connected, 20)
        print(f"STEP start {json.dumps({'connected': start is not None})}", flush=True)
        yield from wait(lambda: False, 2)
        for case in CASES:
            held["events"] = True
            nft(True)
            subprocess.run(["pkill", "-9", "-f", DAEMON])
            off_at = time.monotonic()
            device = window.devices[NAME]
            held["record"] = (device.address, device.port, {"v": "1", "room": "r204", "seat": "07",
                                                            "boot": device.boot})
            held["mode"] = {"newip": "oldip", "renamed": None}.get(case, "cached")
            other = None
            if case == "renamed":
                other = subprocess.Popen(["avahi-publish-service", NAME, "_goldfish-classroom._tcp", "47199", "v=1",
                                          "room=r204", "seat=07", "boot=000000000000"],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            while time.monotonic() - off_at < OFF:
                if case == "expired" and time.monotonic() - off_at >= EXPIRE:
                    held["mode"] = "fail"
                yield
            noticed = not connected()
            start_daemon()
            nft(False)
            held["mode"] = None
            if other:
                yield from wait(lambda: False, 15)
                taken = not connected()
                other.terminate()
            back = yield from wait(connected, 60)
            if other:
                back = back if taken else "connected while the name was taken"
            print(f"STEP {case} {json.dumps({'back': back, 'noticed': noticed, 'off': OFF})}", flush=True)
            if back is None:   # bring it back for the next case
                window.discovery.resolve(NAME)
                yield from wait(connected, 15)
            yield from wait(lambda: False, 2)
        held["events"] = False
        application.quit()

    runner = steps()

    def tick():
        try:
            next(runner)
        except StopIteration:
            return False
        return True

    GLib.timeout_add(250, tick)


application = Adw.Application(application_id="io.github.wi_wissen.GoldfishOS.ClassroomTest5",
                              flags=Gio.ApplicationFlags.NON_UNIQUE)
application.connect("activate", activate)
sys.exit(application.run([]))
