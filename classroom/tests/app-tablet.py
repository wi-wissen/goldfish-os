#!/usr/bin/python3
"""TEST ONLY (tablet-checks.sh): the app Klassenraum with made-up devices of
which one (r204-04) is a tablet with Android: what its menus offer, the
entries for all tablets, reset and kiosk. After each step "STEP <name> <test
state as JSON>" (GOLDFISH_CLASSROOM_TEST_STATE), pictures in OUT (/out).

    app-tablet.py tablet|none       none: without the tablet, as before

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

MODE = sys.argv[1]
SEAT = "04"
if MODE == "tablet":
    os.environ["GOLDFISH_CLASSROOM_TEST_TABLET"] = SEAT
loader = importlib.machinery.SourceFileLoader("app", "/usr/libexec/goldfish-classroom/goldfish-classroom")
app = importlib.util.module_from_spec(importlib.util.spec_from_loader("app", loader))
loader.exec_module(app)
STATE = os.environ["GOLDFISH_CLASSROOM_TEST_STATE"]
OUT = os.environ.get("OUT", "/out")
TABLET, LAPTOP = f"r204-{SEAT}", "r204-02"


def activate(application):
    window = app.ClassroomWindow(application, 8)
    window.present()
    sent, asked = [], []
    command = window.link.command

    def recorded(device, message):
        if message["cmd"] == "kiosk-icons":
            asked.append([device.name, message])
        elif message["cmd"] != "pictures":
            sent.append([device.name, message])
        command(device, message)

    window.link.command = recorded

    def report(name):
        window.write_test_state()

        with open(STATE, encoding="utf-8") as f:
            state = json.load(f)
        state["tablet_menu"] = app.menu_labels(window.devices[TABLET].tile.menu)
        state["laptop_menu"] = app.menu_labels(window.devices[LAPTOP].tile.menu)
        state["devices_menu"] = app.menu_labels(window.controls.devices_menu)
        state["kiosk_mark"] = window.devices[TABLET].tile.kiosk_mark.get_visible()
        label = window.devices[TABLET].tile.kiosk_label
        state["kiosk_label"] = label.get_label() if label.get_visible() else ""
        mark = window.devices[TABLET].tile.gap_mark
        state["gap"] = mark.get_tooltip_text() if mark.get_visible() else ""
        state["files_hint"] = bool(window.controls.kiosk_dialog and window.controls.kiosk_dialog.hint.get_visible())
        state["live_text"] = window.live_state.get_label() if window.open else None
        state["tile_control"] = window.devices[TABLET].tile.actions.lookup_action("control").get_enabled()
        state["sent"], state["asked"] = list(sent), list(asked)
        dialog = window.controls.kiosk_dialog
        # In the order of the list: the name, and whether it has an icon.
        state["kiosk_list"] = [[icon.get_text(), icon.get_custom_image() is not None] for icon in dialog.icons.values()] if dialog else []
        sent.clear()
        print(f"STEP {name} {json.dumps(state)}", flush=True)

    def commands(*lines):
        with open(STATE + ".cmd", "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        window.test_commands()

    def shot(name):
        paintable = Gtk.WidgetPaintable.new(window)
        snapshot = Gtk.Snapshot()
        paintable.snapshot(snapshot, window.get_width(), window.get_height())
        node = snapshot.to_node()
        if node is None:    # nothing drawn; the pictures are for people, not checked
            print(f"no picture {name}: the window is not drawn", file=sys.stderr)
            return
        texture = window.get_native().get_renderer().render_texture(node, None)
        texture.save_to_png(f"{OUT}/{name}.png")

    def settle(seconds=1.2):
        start = time.monotonic()
        while time.monotonic() - start < seconds:
            yield

    def back(name):
        """The tablet was restarted: the first state of a new connection, with nothing in force."""
        sent.clear()
        window.devices[TABLET].fresh = True
        window.on_message({"type": "state", "name": TABLET, "picture": "ok", "platform": "android",
                           "features": ["lock", "reset", "kiosk", "control"], "kiosk_apps": [{"package": "org.example.maths", "name": "Mathe"}],
                           "kiosk_offers": {"home": True, "sets": ["Klassenarbeit", "Leer"]}}, None)
        yield from settle(0.5)
        report(name)

    def steps():
        yield from settle(4)
        report("start")
        if MODE == "none":
            return
        shot("tablet-room")
        commands(f"kiosk {TABLET}")
        yield from settle()
        shot("tablet-kiosk")
        commands("kiosk-start")
        yield from settle()
        report("own")
        asked.clear()
        commands(f"kiosk {TABLET}")
        yield from settle()
        commands("kiosk-start home")
        yield from settle()
        report("home")
        commands(f"kiosk {TABLET}")
        yield from settle()
        window.controls.kiosk_dialog.choices[-1][1].set_active(True)
        yield from settle()
        shot("tablet-website")
        commands("kiosk-start https://anton.example")
        yield from settle()
        report("website")
        commands(f"kiosk {TABLET}")
        yield from settle()
        commands("kiosk-start Leer")
        yield from settle(5)
        report("empty")
        commands("kiosk all")
        yield from settle()
        commands("kiosk-start Klassenarbeit")
        yield from settle()
        report("kiosk")
        shot("tablet-in-kiosk")
        yield from back("restarted")
        yield from settle(1.5)
        # Lifted at the tablet or by a colleague while this app sees it, then a restart.
        state = {"type": "state", "name": TABLET, "picture": "ok", "platform": "android", "features": ["lock", "reset", "kiosk", "control"],
                 "kiosk_apps": [{"package": "org.example.maths", "name": "Mathe"}], "kiosk_offers": {"sets": ["Klassenarbeit"]}}
        window.on_message(state, None)
        yield from settle(0.5)
        yield from back("lifted")
        commands("kiosk all")
        yield from settle()
        commands("kiosk-start Klassenarbeit")
        yield from settle()
        sent.clear()
        commands(f"tile-action {TABLET} kiosk-end")
        yield from settle()
        report("kioskend")
        commands(f"tile-action {TABLET} reset")
        yield from settle(0.5)
        shot("tablet-reset")
        window.controls.dialog.emit("response", "reset")
        window.controls.dialog.force_close()
        yield from settle(0.5)
        report("reset")
        # For all devices: only the tablet takes it.
        window.controls.reset(list(window.devices.values()), True)
        window.controls.dialog.emit("response", "reset")
        window.controls.dialog.force_close()
        yield from settle(0.5)
        report("all")
        # "Meine Dateien" among the apps, and a tablet that cannot stop Android's app for files.
        state = {"type": "state", "name": TABLET, "picture": "ok", "platform": "android", "features": ["lock", "reset", "kiosk", "control"],
                 "kiosk_apps": [{"package": "org.example.maths", "name": "Mathe"}, {"package": "io.github.wi_wissen.goldfish", "name": "Meine Dateien"}],
                 "kiosk": ["org.example.maths"], "incomplete": ["files"]}
        window.on_message(dict(state), None)
        yield from settle(0.5)
        shot("tablet-gap")
        commands(f"kiosk {TABLET}")
        yield from settle()
        shot("tablet-files-hint")
        report("gap")
        window.controls.kiosk_dialog.checks["packages"]["io.github.wi_wissen.goldfish"].set_active(True)
        window.on_message({**state, "incomplete": ["something-new"]}, None)
        yield from settle(0.5)
        report("gapnew")
        window.controls.kiosk_dialog.force_close()
        window.on_message({**{k: v for k, v in state.items() if k != "incomplete"}, "kiosk": []}, None)
        yield from settle(0.5)
        report("gapless")
        sent.clear()
        # A tablet of an older version, which knows only apps: no list, no website, no question for icons.
        window.on_message({"type": "state", "name": TABLET, "picture": "ok", "platform": "android",
                           "features": ["lock", "reset", "kiosk", "control"], "kiosk_apps": [{"package": "org.example.maths", "name": "Mathe"}]}, None)
        yield from settle(0.5)
        asked.clear()
        commands(f"kiosk {TABLET}")
        yield from settle()
        choices = len(window.controls.kiosk_dialog.choices)
        commands("kiosk-start")
        yield from settle()
        report(f"old{choices}")
        window.controls.kiosk(list(window.devices.values()), {"set": "Klassenarbeit"}, 60, True)
        yield from settle(0.5)
        report("oldset")
        window.controls.kiosk(list(window.devices.values()), None, 0, True)
        yield from settle(0.5)
        sent.clear()
        # Its device setup is open: said in the large view, and no Steuern.
        tablet = window.devices[TABLET]
        window.open_device(tablet, "control")
        yield from settle()
        report("control")
        window.on_message({"type": "state", "name": TABLET, "picture": "private", "platform": "android",
                           "features": ["lock", "control"]}, None)
        yield from settle(0.5)
        report("private")
        shot("tablet-private")
        window.on_message({"type": "state", "name": TABLET, "picture": "ok", "platform": "android",
                           "features": ["lock", "control"]}, None)
        yield from settle(0.5)
        report("public")
        window.navigation.pop()
        yield from settle()
        # A tablet that offers less: the count leaves it out, the switch does not reach it.
        device = window.devices[TABLET]
        window.on_message({"type": "state", "name": TABLET, "picture": "ok", "platform": "android",
                           "features": ["lock"]}, None)
        yield from settle(0.5)
        window.controls.set_room("storage", True)
        yield from settle()
        report("less")
        window.open_device(device)
        yield from settle()
        report("view")
        window.controls.power(list(window.devices.values()), "poweroff", True)
        window.controls.dialog.emit("response", "poweroff")
        window.controls.dialog.force_close()
        yield from settle(0.5)
        report("off")

    runner = steps()

    def tick():
        try:
            next(runner)
        except StopIteration:
            application.quit()
            return False
        return True

    GLib.timeout_add(100, tick)


application = Adw.Application(application_id="io.github.wi_wissen.GoldfishOS.ClassroomTest8",
                              flags=Gio.ApplicationFlags.NON_UNIQUE)
application.connect("activate", activate)
sys.exit(application.run([]))
