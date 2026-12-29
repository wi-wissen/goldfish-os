#!/usr/bin/python3
"""The page "Tablets" of the real app Schulserver with its real answers
(goldfish_android.Admin), without a VM, a root helper or a server:

    xvfb-run -s "-screen 0 1200x900x24" python3 server/tests/app-tablets.py OUT

Takes the school's android.json and one with a mistake, uploads an APK and
takes it into the list, and writes OUT/*.png (with ImageMagick's import).
Needs GTK 4 and libadwaita 1.5 or later, dbus-run-session around it if there is no session bus.
"""

import importlib.machinery
import importlib.util
import json
import os
import subprocess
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

import goldfish_android as ga  # noqa: E402

if not hasattr(Adw, "Spinner"):     # before libadwaita 1.6
    Adw.Spinner = lambda **size: Gtk.Spinner(spinning=True, **size)
out = os.path.abspath(sys.argv[1])
os.makedirs(out, exist_ok=True)
work = tempfile.mkdtemp()
ga.STORE, ga.APPS, ga.gs.SERVER_SETTINGS = work + "/android.json", work + "/android", work + "/settings.json"
loader = importlib.machinery.SourceFileLoader("app", os.path.join(REPO, "server/goldfish-server-app"))
app_module = importlib.util.module_from_spec(importlib.util.spec_from_loader("app", loader))
loader.exec_module(app_module)
if not hasattr(Adw, "ToggleGroup"):     # before libadwaita 1.7: not the page tested here
    app_module.ui.StoragePage = app_module.ui.Page
admin, failures = ga.Admin(), ["it did not get to its end"]


def ask(_window, request):
    if request["command"] == "devices":
        return {"devices": []}
    if request["command"].startswith("tablets_"):
        return json.loads(json.dumps(admin.answer(request)))
    return {"accounts": 0, "groups": 0}


def main_loop(work):
    """WORK() in the main loop; its result."""
    done, result = threading.Event(), []
    GLib.idle_add(lambda: (result.append(work()), done.set(), GLib.SOURCE_REMOVE)[2])
    if not done.wait(20):
        raise AssertionError("the app hangs")
    return result[0]


def until(condition, what):
    end = time.monotonic() + 15
    while not main_loop(condition):
        if time.monotonic() > end:
            raise AssertionError(what)
        time.sleep(0.1)


def picture(name):
    time.sleep(0.8)
    subprocess.run(["import", "-window", "root", f"{out}/{name}.png"], check=True)


def answer_dialog(window, response, name):
    until(lambda: window.get_visible_dialog() is not None, "no dialog")
    dialog = main_loop(window.get_visible_dialog)
    body = main_loop(dialog.get_body)
    picture("dialog-" + name)
    main_loop(lambda: (dialog.emit("response", response), dialog.force_close()))
    until(lambda: window.get_visible_dialog() is not dialog, "the dialog stays")
    return body


def search_free(window, page):
    """Finds a free app, begins the list with it, and takes it out again."""
    ui = app_module.ui
    raw = json.dumps({"version": 1, "time": 1, "apps": [
        ["org.krita", "ab" * 32, "Krita", "", "Professional painting program", "Professionelles Malprogramm", ""],
        ["org.example.draw", "ab" * 32, "Drawing pad", "Malblock", "", "Malen mit den Fingern", "an"]]}).encode()
    with mock.patch.object(ui.free_apps, "load", lambda: ui.free_apps.FreeApps(raw)):
        main_loop(page.search_apps)
        until(lambda: ui.FreeAppsDialog.loaded is not None, "the list is not loaded")
    dialog = main_loop(window.get_visible_dialog)
    picture("search-empty")
    main_loop(lambda: dialog.search.set_text("mal"))
    until(lambda: dialog.stack.get_visible_child_name() == "list", "nothing found")
    picture("search-found")
    main_loop(lambda: dialog.choose(ui.FreeAppsDialog.loaded.search("krita")[0]))
    until(lambda: isinstance(window.get_visible_dialog(), Adw.AlertDialog), "no question")
    assert "Krita" in answer_dialog(window, "ok", "begin-list")
    until(lambda: page.data["file"] and page.data["file"]["free"] == ["org.krita"], "Krita is not in the list")
    picture("free-app")
    main_loop(lambda: page.remove_free("org.krita"))
    answer_dialog(window, "ok", "remove-free")
    until(lambda: page.data["file"]["free"] == [], "Krita stays")


def switch_extra(window, page):
    """Honeydew is offered, switched off; the first extra app begins the list."""
    def switch():
        found, todo = [], [page]
        while todo:
            widget = todo.pop()
            if isinstance(widget, Adw.SwitchRow):
                found.append(widget)
            child = widget.get_first_child()
            while child:
                todo.append(child)
                child = child.get_next_sibling()
        assert [row.get_title() for row in found] == ["Honeydew"], found
        return found[0]
    assert not main_loop(lambda: switch().get_active()), "Honeydew is on from the start"
    for response, wanted in (("cancel", None), ("ok", {"version": 1, "extra": ["music-studio"]})):
        main_loop(lambda: switch().set_active(True))
        assert "Honeydew" in answer_dialog(window, response, "extra-" + response)
        until(lambda want=wanted: ga.load() == want and switch().get_active() == bool(want), "the switch is wrong after " + response)
    picture("extra")
    main_loop(lambda: switch().set_active(False))
    until(lambda: ga.load() == {"version": 1} and not switch().get_active(), "Honeydew stays")
    main_loop(page.remove_file)
    answer_dialog(window, "ok", "remove-list")
    until(lambda: page.data["file"] is None, "the file stays")


def checks(window):
    until(lambda: hasattr(window, "pages"), "no window")
    page = window.pages["tablets"]
    until(lambda: "distribute" in page.data, "no status")
    picture("empty")
    switch_extra(window, page)
    search_free(window, page)
    files = {"good": {"version": 1, "apps": [{"package": "org.localsend.localsend_app", "source": "fdroid"},
                                             {"package": "org.example.missing", "source": "server", "signer": "a" * 64}],
                      "kiosk": {"enabled": True, "packages": ["org.localsend.localsend_app"]}},
             "wrong": {"version": 1, "apps": [{"package": "x", "source": "fdroid"}]}}
    for name, data in files.items():
        path = f"{work}/{name}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        main_loop(lambda p=path: page.take_file(p))
        until(lambda: page.data["file"] is not None, "the file is not taken")
    assert "Zeile 5" in answer_dialog(window, "ok", "wrong-file"), "no reason for the wrong file"
    apk = os.path.join(HERE, "apks/app-1.apk")
    page.PIECE = 3000
    main_loop(lambda: page.take_apk(apk))
    body = answer_dialog(window, "ok", "add-app")
    assert "org.example.school, Version 1.0" in body and "04e06a10" in body, body
    until(lambda: [a["version_code"] for a in page.data["apps"]] == [1], "not taken")
    main_loop(lambda: page.take_apk(apk.replace("app-1", "app-2")))
    until(lambda: [a["version_code"] for a in page.data["apps"]] == [2], "version 2 not taken")
    with open(ga.gs.SERVER_SETTINGS, "w", encoding="utf-8") as f:
        f.write('{"distribute": true}')
    main_loop(page.refresh)
    until(lambda: page.data["distribute"], "not distributed")
    time.sleep(6)                   # the notes at the bottom are gone
    picture("page")
    main_loop(lambda: page.remove_app("org.example.school"))
    answer_dialog(window, "ok", "remove-app")
    until(lambda: page.data["missing"] == ["org.example.missing", "org.example.school"], "the APK stays")
    main_loop(page.remove_file)
    answer_dialog(window, "ok", "remove-file")
    until(lambda: page.data["file"] is None, "the file stays")


def activate(app):
    GLib.timeout_add_seconds(80, app.quit)
    try:
        window = app_module.ServerWindow(app, page="tablets", options={"window_size": "1100x800"})
        window.present()
    except Exception:
        app.quit()
        raise

    def run():
        try:
            checks(window)
            failures.clear()
            print("PASS: the page Tablets")
        except BaseException as error:  # noqa: BLE001 - reported here
            print(f"FAIL: {type(error).__name__}: {error}")
            subprocess.run(["import", "-window", "root", f"{out}/failure.png"])
        GLib.idle_add(app.quit)
    threading.Thread(target=run, daemon=True).start()


def authorize(window, _button=None):
    window.build()
    window.show_page("tablets")


with mock.patch.object(app_module.ServerWindow, "authorize", authorize), \
        mock.patch.object(app_module.ServerWindow, "ask", ask):
    application = Adw.Application(application_id="io.github.wi_wissen.GoldfishOS.ServerTest")
    application.connect("activate", activate)
    application.run([])
sys.exit(1 if failures else 0)
