#!/usr/bin/python3
"""Gerät entfernen and the steps after a lost device in the real app
Schulserver, with the real answers of goldfish_server_rekey, without a VM, a
root helper or a server:

    xvfb-run -s "-screen 0 1200x900x24" python3 server/tests/app-remove.py OUT

Removes a lost device, sets the secrets anew one by one and writes OUT/*.png.
Needs GTK 4 and libadwaita 1.7 or later (as in the image), dbus-run-session
around it if there is no session bus.
"""

import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import threading
import time
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(REPO, part) for part in ("server", "system/usr/lib/goldfish")]
os.environ.setdefault("GSK_RENDERER", "cairo")
import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

import goldfish_server_rekey as rekey  # noqa: E402

out = os.path.abspath(sys.argv[1])
os.makedirs(out, exist_ok=True)
rekey.REMOVED = tempfile.mkdtemp() + "/removed.json"
rekey.gs.distributing = lambda: True
now = {step[0]: "old " + step[0] for step in rekey.STEPS}
rekey.secrets_now = lambda: now
loader = importlib.machinery.SourceFileLoader("app", os.path.join(REPO, "server/goldfish-server-app"))
app_module = importlib.util.module_from_spec(importlib.util.spec_from_loader("app", loader))
loader.exec_module(app_module)
devices = [{"id": "s", "name": "r12-01", "room": "r12", "self": True}, {"id": "a", "name": "r12-02", "room": "r12"},
           {"id": "b", "name": "r14-07", "room": "r14"}]
opened, failures = [], ["it did not get to its end"]


def ask(_window, request):
    command = request["command"]
    if command == "devices":
        return {"devices": [dict(d) for d in devices]}
    if command == "remove_device":
        device = next(d for d in devices if d["id"] == request["id"])
        devices.remove(device)
        rekey.removed(device["id"], device["name"], request["lost"])
        return {"ok": True, "name": device["name"]}
    if command == "rekey":
        return rekey.state()
    if command == "rekey_finish":
        rekey.finish()
        return {"ok": True}
    return {"accounts": 0, "groups": 0}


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


def names(window):
    return [window.store.get_item(i).device["name"] for i in range(window.store.get_n_items())]


def remove(window, device_id, lost, name):
    main_loop(lambda: window.activate_action("win.remove", GLib.Variant("s", device_id)))
    until(lambda: isinstance(window.get_visible_dialog(), Adw.AlertDialog), "no question")
    dialog = main_loop(window.get_visible_dialog)
    assert main_loop(lambda: dialog.get_extra_child().get_active()), "lost is not chosen from the start"
    main_loop(lambda: dialog.get_extra_child().set_active(lost))
    picture(window, name)
    main_loop(lambda: (dialog.emit("response", "remove"), dialog.force_close()))


def checks(window):
    until(lambda: len(names(window)) == 3, "no devices")
    main_loop(lambda: window.activate_action("win.remove", GLib.Variant("s", "s")))
    assert main_loop(window.get_visible_dialog) is None, "the server itself can be removed"
    remove(window, "a", False, "1-ask")
    until(lambda: names(window) == ["r12-01", "r14-07"], "r12-02 stays")
    assert not main_loop(window.rekey_banner.get_revealed), "steps for a device that was not lost"

    remove(window, "b", True, "2-ask-lost")
    steps = app_module.ui.RekeyDialog
    until(lambda: isinstance(window.get_visible_dialog(), steps), "no steps")
    dialog = main_loop(window.get_visible_dialog)
    order = main_loop(lambda: list(dialog.rows))
    assert order == ["pairing", "admin", "classroom", "wifi"], order
    picture(window, "3-steps")
    main_loop(lambda: dialog.rows["wifi"].button.emit("clicked"))
    assert opened == [["/usr/bin/goldfish-device-setup", "--page", "network"]], opened
    for step in order:
        assert not main_loop(dialog.rows[step].tick.get_visible), step
        now[step] = "new " + step
        until(lambda s=step: dialog.rows[s].tick.get_visible(), f"no tick for {step}")
        if step == "admin":
            picture(window, "4-half")
    assert main_loop(dialog.end.get_label) in ("Fertig", "Done")
    main_loop(dialog.force_close)
    time.sleep(0.5)
    assert main_loop(window.rekey_banner.get_revealed), "no banner"
    picture(window, "5-banner")
    main_loop(window.rekey_dialog)
    until(lambda: isinstance(window.get_visible_dialog(), steps), "the banner shows no steps")
    main_loop(lambda: window.get_visible_dialog().end.emit("clicked"))
    until(lambda: not window.rekey_banner.get_revealed(), "the banner stays")


def activate(app):
    GLib.timeout_add_seconds(90, app.quit)
    window = app_module.ServerWindow(app, page="geraete", options={"window_size": "1100x800"})
    window.present()

    def run():
        try:
            checks(window)
            failures.clear()
            print("PASS: a device removed, the steps after it")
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
