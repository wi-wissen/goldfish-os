#!/usr/bin/python3
"""TEST ONLY (sidebar-checks.sh): the pane "Alle Geräte" of the app
Klassenraum, with eight made-up devices (--simulate 8: room r204, seven
connected, 07 off; seat 03 locked, internet blocked on all, network drives
on 01-04, LocalSend on 01, 02, the web filter on 05, 08, USB sticks on 02, 03, media devices on 03,
08). Prints "STEP <name> <JSON>" after each
step (the app's test state) and writes pictures of the window to /out.

    wide       the default size: the pane beside the tiles, the counts of
               the devices that differ from their switch (sidebar-wide.png)
    storage    USB-Sticks switched on in the pane: all seven, no count
    single     then r204-05's USB sticks off in its tile's menu: 6 von 7
    lock       Bildschirme switched on in the pane: all eight locked
    unlock     Bildschirme off: none locked, also r204-03 (locked by itself
               before)
    storageoff USB-Sticks off: none, also the seven
    menu       the switch "USB-Sticks gesperrt" of the menu "Geräte" on:
               the pane follows (all eight)
    webfilter  the web filter on, its settings opened with the gear and
               changed (webfilter-block.png)
    webfilterallow   only certain pages allowed (webfilter-allow.png)
    webfilterclosed  a device says that it closed a Firefox without the filter
    hidden     the pane's toggle off: the menu "Geräte" is back, the tiles
               take the width
    app-sidebar.py narrow   (the window opened 700 px wide)
    narrow     no pane, no toggle, the menu "Geräte" (sidebar-narrow.png)

Run with a Wayland display.
"""

import importlib.machinery
import importlib.util
import json
import os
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

STATE = os.environ["GOLDFISH_CLASSROOM_TEST_STATE"]
MODE = sys.argv[1] if len(sys.argv) > 1 else "wide"


def activate(application):
    window = app.ClassroomWindow(application, 8)
    if MODE == "narrow":
        window.set_default_size(700, 700)
    window.present()

    def report(name):
        window.write_test_state()
        with open(STATE, encoding="utf-8") as f:
            print(f"STEP {name} {f.read()}", flush=True)

    def command(*lines):
        with open(STATE + ".cmd", "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        window.test_commands()

    def shot(name):
        paintable = Gtk.WidgetPaintable.new(window)
        snapshot = Gtk.Snapshot()
        paintable.snapshot(snapshot, window.get_width(), window.get_height())
        texture = window.get_native().get_renderer().render_texture(snapshot.to_node(), None)
        texture.save_to_png(f"/out/{name}.png")

    def settle(seconds=1.5):
        start = time.monotonic()
        while time.monotonic() - start < seconds:
            yield

    def steps():
        start = time.monotonic()
        while len(window.devices) < 8 and time.monotonic() - start < 20:
            yield
        yield from settle(3)
        if MODE == "narrow":
            report("narrow")
            shot("sidebar-narrow")
            return
        report("wide")
        shot("sidebar-wide")
        command("sidebar-switch storage on")
        yield from settle()
        report("storage")
        window.devices["r204-05"].tile.actions.change_action_state("storage", GLib.Variant("b", False))
        yield from settle()
        report("single")
        shot("sidebar-mixed")
        command("sidebar-switch locked on")
        yield from settle()
        report("lock")
        command("sidebar-switch locked off")
        yield from settle()
        report("unlock")
        command("sidebar-switch storage off")
        yield from settle()
        report("storageoff")
        command("switch storage on")
        yield from settle()
        report("menu")
        command("sidebar-switch webfilter on", "webfilter-settings")
        yield from settle()
        dialog = window.controls.webfilter_dialog
        for text in ("no website", "https://www.example.org/"):
            dialog.entries["block"].set_text(text)
            dialog.entries["block"].emit("apply")
        dialog.switches["games"].set_active(False)
        yield from settle()
        report("webfilter")
        shot("webfilter-block")
        dialog.modes["allow"].set_active(True)
        dialog.on_remove("allow", "schulki.de")
        yield from settle()
        report("webfilterallow")
        shot("webfilter-allow")
        dialog.close()
        device = window.devices["r204-02"]
        window.controls.on_state(device, {"webfilter": True, "webfilter_closed": 1})
        yield from settle()
        report("webfilterclosed")
        shot("webfilter-room")
        command("sidebar off")
        yield from settle()
        report("hidden")

    runner = steps()

    def tick():
        try:
            next(runner)
        except StopIteration:
            application.quit()
            return False
        return True

    GLib.timeout_add(250, tick)


application = Adw.Application(application_id="io.github.wi_wissen.GoldfishOS.ClassroomTest7",
                              flags=Gio.ApplicationFlags.NON_UNIQUE)
application.connect("activate", activate)
sys.exit(application.run([]))
