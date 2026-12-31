#!/usr/bin/python3
"""TEST ONLY (rejoin-checks.sh): the app Klassenraum against the device of
the container (r204-07) through what happens in a classroom besides the
plain commands. Prints "STEP <name> <JSON>" after each step: the app's test
state (GOLDFISH_CLASSROOM_TEST_STATE) with "probe" (what the step measured).

    locked     "Alle sperren", the room's switches Internet and Laufwerke on
    off        a hard power off: TCP on port 47100 dropped (a half-open
               connection), goldfish-classroomd killed (SIGKILL, no goodbye),
               the internet block lifted as a restart does; Avahi's events
               for r204-07 are held back and resolving it fails, as on a
               teacher PC whose Avahi still has the old service cached;
               probe: seconds until the app noticed
    rejoined   the device "boots" again (new boot ID, port open, resolving
               works, still no new Avahi event); probe: seconds until it was
               back, connected, and locked and blocked again
    user       guest signed in to "Meine Dateien" as anna (SetUser)
    hidden     the window as if minimised; probe: Viewed, Connected, capture
    signhidden a sign raised while hidden: a desktop notification
    shown      back; probe: Viewed, capture
    viewopen   the large view open: overview pictures off for the device
    asleep     the device goes to standby (logind's PrepareForSleep, from
               python-dbusmock); probe: seconds until the app showed it
    awake      it wakes up; probe: seconds until connected again
    minimize   the window really minimised (Mutter's suspended state);
               probe: whether the app saw it (informational)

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
NAME = "r204-07"
SCHULE = ["runuser", "-u", "guest", "--", "env", "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus"]
BUS = ["io.github.wi_wissen.GoldfishOS.Classroom", "/io/github/wi_wissen/GoldfishOS/Classroom",
       "io.github.wi_wissen.GoldfishOS.Classroom1"]
DAEMON = "/usr/libexec/goldfish-classroom/goldfish-classroomd"

# The stale Avahi cache of a teacher PC after a hard power off.
held = {"events": False, "resolve_fails": False}
on_signal = app.Discovery.on_signal
resolve = app.Discovery.resolve


def held_on_signal(self, connection, sender, path, interface, member, parameters):
    if held["events"] and member in ("ItemNew", "ItemRemove") and parameters.unpack()[2] == NAME:
        return
    on_signal(self, connection, sender, path, interface, member, parameters)


def held_resolve(self, name, domain="local", failed=None):
    if held["resolve_fails"] and name == NAME:
        if failed:
            GLib.timeout_add(500, lambda: failed() and False)
        return
    resolve(self, name, domain, failed)


app.Discovery.on_signal = held_on_signal
app.Discovery.resolve = held_resolve


def prop(name):
    out = subprocess.run(["busctl", "get-property", *BUS, name], capture_output=True, text=True).stdout.strip()
    return out == "b true"


def capture_runs():
    return subprocess.run(["pgrep", "-u", "guest", "-f", "goldfish-classroom-capture"],
                          capture_output=True).returncode == 0


def nft(rule_on):
    if rule_on:
        subprocess.run(["nft", "add table inet gftest"], check=False)
        subprocess.run(["nft", "add chain inet gftest input { type filter hook input priority -10 ; }"], check=False)
        subprocess.run(["nft", "add rule inet gftest input tcp dport 47100 drop"], check=False)
        subprocess.run(["nft", "add rule inet gftest input tcp sport 47100 drop"], check=False)
    else:
        subprocess.run(["nft", "delete table inet gftest"], check=False)


def start_daemon(boot):
    subprocess.Popen(["nsenter", "-t", "1", "-u", "sh", "-c",
                      f"exec env GOLDFISH_CLASSROOM_TEST_BOOT={boot} {DAEMON} >> /out/daemon.log 2>&1"])


def logind_sleep(going):
    subprocess.run(["busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1",
                    "org.freedesktop.DBus.Mock", "EmitSignal", "sssav", "org.freedesktop.login1.Manager",
                    "PrepareForSleep", "b", "1", "b", "true" if going else "false"], check=False)


def activate(application):
    window = app.ClassroomWindow(application, 0)
    window.present()
    controls = window.controls

    def device():
        return window.devices.get(NAME)

    def report(name, **probe):
        window.write_test_state()
        with open(STATE, encoding="utf-8") as f:
            state = json.load(f)
        state["probe"] = probe
        print(f"STEP {name} {json.dumps(state)}", flush=True)

    def wait(condition, seconds):
        """Yields until CONDITION holds (or SECONDS passed); the time it took, or None."""
        start = time.monotonic()
        while time.monotonic() - start < seconds:
            try:
                if condition():
                    return round(time.monotonic() - start, 1)
            except Exception:   # noqa: BLE001 (a test: the device may not be there yet)
                pass
            yield
        return None

    def connected():
        return device() is not None and device().connection == "connected"

    def steps():
        yield from wait(connected, 20)
        yield from wait(lambda: False, 2)
        window.lock(list(window.devices.values()), True, everyone=True)
        controls.switches["internet"].set_active(True)
        controls.switches["drives"].set_active(True)
        controls.switches["localsend"].set_active(True)
        yield from wait(lambda: device().locked and device().internet and device().drives and device().localsend, 10)
        report("locked")

        # Hard power off.
        held["events"] = held["resolve_fails"] = True
        nft(True)
        subprocess.run(["pkill", "-9", "-f", DAEMON])
        # A restart lifts the firewall blocks (runtime configuration only).
        for policy in ("goldfish-classroom-nointernet", "goldfish-classroom-nolocalsend-in",
                       "goldfish-classroom-nolocalsend-out"):
            subprocess.run(["firewall-cmd", "-q", "--policy", policy, "--add-disable"])
        noticed = yield from wait(lambda: not connected(), 40)
        # Off for a while longer: the app tries in vain.
        yield from wait(lambda: False, 12)
        report("off", noticed=noticed)

        # It boots again.
        start_daemon("b00700000002")
        yield from wait(lambda: subprocess.run(["busctl", "status", BUS[0]], capture_output=True).returncode == 0, 10)
        nft(False)
        held["resolve_fails"] = False
        back = yield from wait(lambda: connected() and device().locked and device().internet and device().drives
                               and device().localsend, 45)
        yield from wait(lambda: False, 1)
        report("rejoined", back=back, locked=prop("Locked"), internet=prop("InternetBlocked"),
               drives=prop("DrivesLocked"), localsend=prop("LocalSendBlocked"))
        held["events"] = False

        # "Meine Dateien": who is signed in.
        subprocess.run(SCHULE + ["busctl", "call", *BUS, "SetUser", "s", "anna"])
        yield from wait(lambda: device().user == "anna", 5)
        report("user")
        subprocess.run(SCHULE + ["busctl", "call", *BUS, "SetUser", "s", ""])

        # Minimised: no pictures, no indicator "Fernansicht aktiv".
        yield from wait(lambda: prop("Viewed"), 10)
        viewed_before = prop("Viewed")
        window.test_hidden = True
        window.sync_pictures()
        stopped = yield from wait(lambda: not prop("Viewed") and not capture_runs(), 10)
        report("hidden", viewed_before=viewed_before, stopped=stopped, viewed=prop("Viewed"),
               connected=prop("Connected"), capture=capture_runs())
        subprocess.run(SCHULE + ["busctl", "call", *BUS, "SetSign", "s", "question"])
        yield from wait(lambda: any("Question" in n for n in window.notifications), 5)
        report("signhidden")
        controls.clear_signs([device()])
        window.test_hidden = False
        window.sync_pictures()
        resumed = yield from wait(lambda: prop("Viewed") and capture_runs(), 10)
        report("shown", resumed=resumed, viewed=prop("Viewed"))

        # The large view counts for itself.
        window.open_device(device())
        yield from wait(lambda: window.view and window.view.client.updates > 0, 10)
        report("viewopen", viewed=prop("Viewed"))
        window.navigation.pop()
        yield from wait(lambda: False, 2)

        # Standby.
        logind_sleep(True)
        asleep = yield from wait(lambda: device().connection == "asleep", 10)
        report("asleep", asleep=asleep)
        yield from wait(lambda: False, 2)
        logind_sleep(False)
        awake = yield from wait(connected, 30)
        report("awake", awake=awake)

        # A real minimise (informational: Mutter's suspended state).
        window.minimize()
        seen = yield from wait(lambda: not window.visible_on_screen(), 6)
        report("minimize", seen=seen)
        application.quit()

    runner = steps()

    def tick():
        try:
            next(runner)
        except StopIteration:
            return False
        return True

    GLib.timeout_add(250, tick)


application = Adw.Application(application_id="io.github.wi_wissen.GoldfishOS.ClassroomTest3",
                              flags=Gio.ApplicationFlags.NON_UNIQUE)
application.connect("activate", activate)
sys.exit(application.run([]))
