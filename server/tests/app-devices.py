#!/usr/bin/python3
"""The page "Geräte" of the real app Schulserver with a laptop and tablets
(goldfish_tablets), without a VM, a root helper or a server:

    xvfb-run -s "-screen 0 1200x900x24" python3 server/tests/app-devices.py OUT

Looks at the two versions of a tablet, their states, the warnings and the
question before an update, and writes OUT/*.png. Needs GTK 4 and libadwaita
1.5 or later, dbus-run-session around it if there is no session bus.
"""

import importlib.machinery
import importlib.util
import os
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(REPO, part) for part in ("server", "system/usr/lib/goldfish")]
os.environ.setdefault("GSK_RENDERER", "cairo")
os.environ["LANGUAGE"] = "de"
import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

import goldfish_server as gs  # noqa: E402

out = os.path.abspath(sys.argv[1])
os.makedirs(out, exist_ok=True)
loader = importlib.machinery.SourceFileLoader("app", os.path.join(REPO, "server/goldfish-server-app"))
app_module = importlib.util.module_from_spec(importlib.util.spec_from_loader("app", loader))
loader.exec_module(app_module)
if not hasattr(Adw, "Spinner"):     # before libadwaita 1.6
    Adw.Spinner = lambda **size: Gtk.Spinner(spinning=True, **size)
if not hasattr(Adw, "ToggleGroup"):     # before libadwaita 1.7: not the page tested here
    app_module.ui.StoragePage = app_module.ui.Page
opened, failures, asked = [], ["it did not get to its end"], []


def ago(days):
    return str(date.today() - timedelta(days=days))


TABLET = {"room": "r12", "model": "Tab A9", "image_version": "Guppy 0.3.0", "image_state": "current", "android_version": "14",
          "android_patch": ago(40), "android_state": "waiting", "android_waiting_since": ago(12), "android_support_end": ago(-60)}
REPORTS = {"r12-01": {"room": "r12", "image_version": "2026.12.22.1", "updates": "stable"},
           "r12-02": TABLET,
           "r12-03": {**TABLET, "image_state": "loading", "android_version": "12", "android_patch": ago(400), "android_state": "current",
                      "android_support_end": ago(300)},
           "r12-04": {"room": "r12", "image_version": "Guppy 0.2.0", "updates": "stable"},
           "r12-05": {**TABLET, "image_state": "<b>", "android_version": "14</span>", "android_state": ["x"]}}
devices = [{**gs.clean_inventory({"name": name, **report}), "id": name, "last_seen": datetime.now(timezone.utc).isoformat(timespec="seconds")} for name, report in REPORTS.items()]


def ask(_window, request):
    if request["command"] == "devices":
        return {"devices": [dict(d) for d in devices]}
    if request["command"] == "power":
        asked.append((request["action"], request["names"]))
        return {"results": {name: "ok" for name in request["names"]}}
    return {}


def main_loop(work):
    """WORK() in the main loop; its result."""
    done, result = threading.Event(), []

    def run():
        try:
            result.append(work())
        except Exception as error:  # noqa: BLE001 - raised in the thread
            result.append(error)
        done.set()
        return GLib.SOURCE_REMOVE
    GLib.idle_add(run)
    if not done.wait(20):
        raise AssertionError("the app hangs")
    if isinstance(result[0], Exception):
        raise result[0]
    return result[0]


def until(condition, what):
    end = time.monotonic() + 15
    while not main_loop(condition):
        if time.monotonic() > end:
            raise AssertionError(what)
        time.sleep(0.1)


def picture(window, name):
    def save():
        width, height = window.get_width(), window.get_height()
        snapshot = Gtk.Snapshot()
        Gtk.WidgetPaintable(widget=window).snapshot(snapshot, width, height)
        window.get_native().get_renderer().render_texture(snapshot.to_node(), None).save_to_png(f"{out}/{name}.png")
    time.sleep(0.8)
    main_loop(save)


def checks(window):
    until(lambda: window.store.get_n_items() == len(REPORTS), "no devices")
    time.sleep(1)
    cells = {d["name"]: main_loop(lambda d=d: window.cell_text(d, "image_version")) for d in devices}
    day = (date.today() - timedelta(days=12)).strftime("%d.%m.%Y")
    assert cells == {"r12-01": "2026.12.22.1", "r12-02": f"Guppy 0.3.0 · aktuell\nAndroid 14 · Update wartet seit {day}",
                     "r12-03": "Guppy 0.3.0 · Update wird geladen\nAndroid 12 · kein Update gemeldet", "r12-04": "Guppy 0.2.0",
                     "r12-05": "Guppy 0.3.0"}, cells
    picture(window, "devices")
    versions = main_loop(lambda: [window.versions.get_model().get_string(i) for i in range(window.versions.get_model().get_n_items())])
    assert versions == ["Alle Versionen", "Guppy 0.3.0", "Guppy 0.2.0", "2026.12.22.1", "Android 14", "Android 12"], versions
    main_loop(lambda: window.versions.set_selected(5))
    assert main_loop(lambda: [d["name"] for d in window.shown()]) == ["r12-03"]
    main_loop(lambda: window.versions.set_selected(0))

    # The question comes only if a tablet is among them.
    main_loop(lambda: window.ask_power("update", "r12-01"))
    until(lambda: asked == [("update", ["r12-01"])], "the laptop's update does not start at once")
    main_loop(lambda: window.ask_power("update", "r12-04"))
    until(lambda: isinstance(window.get_visible_dialog(), Adw.AlertDialog), "no question for a tablet")
    dialog = main_loop(window.get_visible_dialog)
    assert "startet das Tablet danach von selbst neu" in main_loop(dialog.get_body)
    picture(window, "update-one")
    main_loop(lambda: (dialog.emit("response", "cancel"), dialog.force_close()))
    until(lambda: window.get_visible_dialog() is None, "the question stays")
    main_loop(lambda: window.ask_power("update", ""))
    until(lambda: isinstance(window.get_visible_dialog(), Adw.AlertDialog), "no question for all")
    dialog = main_loop(window.get_visible_dialog)
    assert main_loop(dialog.get_body).startswith("Tablets unter den 5 Geräten: 4. "), main_loop(dialog.get_body)
    picture(window, "update")
    assert len(asked) == 1, asked
    main_loop(lambda: (dialog.emit("response", "go"), dialog.force_close()))
    until(lambda: asked[1:] == [("update", list(REPORTS))], "the update does not start")

    # The details: the warnings in words; a laptop has the one version as before.
    main_loop(lambda: window.show_details(devices[2]))
    details = main_loop(lambda: dict(window.details))
    assert details["Guppy"] == "0.3.0 · Update wird geladen" and details["Android"] == "12 · kein Update gemeldet" and "Version" not in details, details
    assert "keine Sicherheitsupdates mehr" in details["Warnung"] and "Der Sicherheitsstand ist vom" in details["Warnung"], details
    picture(window, "details")
    main_loop(lambda: window.get_visible_dialog().force_close())
    main_loop(lambda: window.show_details(devices[0]))
    details = main_loop(lambda: dict(window.details))
    assert details["Version"] == "2026.12.22.1" and not {"Guppy", "Android", "Warnung"} & set(details), details


def activate(app):
    GLib.timeout_add_seconds(90, app.quit)
    window = app_module.ServerWindow(app, page="geraete", options={"window_size": "1100x800"})
    window.present()

    def run():
        try:
            checks(window)
            failures.clear()
            print("PASS: the devices with their versions")
        except BaseException as error:  # noqa: BLE001 - reported here
            print(f"FAIL: {type(error).__name__}: {error}")
        GLib.idle_add(app.quit)
    threading.Thread(target=run, daemon=True).start()


def authorize(window, _button=None):
    window.build()
    window.refresh()


with mock.patch.object(app_module.ServerWindow, "authorize", authorize), \
        mock.patch.object(app_module.ServerWindow, "ask", ask), \
        mock.patch.object(app_module.ui.subprocess, "Popen", lambda command: opened.append(command)):
    application = Adw.Application(application_id="io.github.wi_wissen.GoldfishOS.ServerTest")
    application.connect("activate", activate)
    application.run([])
sys.exit(1 if failures else 0)
