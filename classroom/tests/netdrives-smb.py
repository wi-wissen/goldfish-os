#!/usr/bin/python3
"""TEST ONLY (netdrives-smb-checks.sh): "Meine Dateien" (a copy of
netdrives/goldfish-netdrives with its own configuration, PROGRAM) as schule
against a real Samba server with two shares on one host (anna's home
"anna$" and "tausch", as a school's Windows server has them). Prints
"STEP <name> <JSON>" after each step:

    signedin   signed in as anna: both shares mounted and named in Files
               (the volume monitor goldfish-netdrives-volumes)
    double     signed out while the home share is unmounted at the same
               time from elsewhere (the double unmount: gvfs answers "object
               does not exist at /org/gtk/vfs/mount/N"): signed out, no
               question
    open       signed in again, a file on "tausch" kept open; then waits
               for the caller to lock the drives (DrivesLocked); right after
               the program reacts, the mounts are unmounted once more
    locked     after the lock: no window asks anything, nothing mounted,
               no name left in Files, the notification "Netzlaufwerke wurden
               getrennt"; then waits for the unlock
    again      signed in again after the unlock
    external   "tausch" unmounted from elsewhere (as in Files): only the
               home share is left, named and in the menu

The JSON has "windows" (the titles or headings of the program's visible
windows and dialogs), "mounts" (the smb mounts of gvfs, by address),
"named" (the drives the volume monitor names: [name, address]), "files"
(the names of the smb entries Files shows: mounts that no volume shadows,
as its sidebar takes them), "bookmarks" (smb lines of GTK's bookmarks,
which are no longer written), "signed_in", "alert" (a "Nicht abgemeldet" is open),
"notifications" (their titles).

    netdrives-smb.py PROGRAM
"""

import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import time

from gi.repository import Gio, GLib

loader = importlib.machinery.SourceFileLoader("netdrives", sys.argv[1])
spec = importlib.util.spec_from_loader("netdrives", loader)
netdrives = importlib.util.module_from_spec(spec)
loader.exec_module(netdrives)
notifications = []
held = []   # the open file's stream


def visible_windows():
    from gi.repository import Adw, Gtk
    titles = []
    for window in Gtk.Window.list_toplevels():
        if window.get_visible():
            titles.append(window.get_title() or "")
    app = Gio.Application.get_default()
    if isinstance(getattr(app, "alert", None), Adw.AlertDialog) and app.alert.get_root() is not None:
        titles.append(app.alert.get_heading())
    return titles


def smb_mounts():
    # The real mounts of gvfs; the volume monitor's named entries are
    # shadow mounts, which have a volume.
    return sorted(m.get_root().get_uri() for m in Gio.VolumeMonitor.get().get_mounts()
                  if m.get_volume() is None and m.get_root().get_uri_scheme() == "smb")


def files_names():
    return sorted(m.get_name() for m in Gio.VolumeMonitor.get().get_mounts()
                  if not m.is_shadowed() and m.get_root().get_uri_scheme() == "smb")


def named():
    try:
        reply = Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
            netdrives.VOLUMES_BUS, netdrives.VOLUMES_PATH, netdrives.VOLUMES_INTERFACE, "GetDrives",
            None, GLib.VariantType("(a(ss))"), Gio.DBusCallFlags.NO_AUTO_START, 5000, None)
    except GLib.Error as error:
        return [["error", error.message]]
    return sorted([n, u] for n, u in reply.unpack()[0])


def bookmarks():
    path = os.path.join(GLib.get_user_config_dir(), "gtk-3.0", "bookmarks")
    try:
        with open(path, encoding="utf-8") as f:
            return [line for line in f.read().splitlines() if line.startswith("smb://")]
    except OSError:
        return []


def report(name, **extra):
    app = Gio.Application.get_default()
    state = {"windows": visible_windows(), "mounts": smb_mounts(), "named": named(),
             "files": files_names(), "bookmarks": bookmarks(),
             "signed_in": app.signed_in_as, "alert": app.alert is not None,
             "notifications": list(notifications), "drives": [n for n, _u in app.mounted], **extra}
    print(f"STEP {name} {json.dumps(state)}", flush=True)


def steps():
    app = Gio.Application.get_default()
    while app is None or getattr(app, "window", None) is None:
        yield
        app = Gio.Application.get_default()
    original = app.send_notification
    app.send_notification = lambda tag, n: notifications.append(tag) or original(tag, n)

    def sign_in():
        app.show_window()
        app.user_row.set_text("anna")
        app.password_row.set_text("secret")
        app.sign_in()

    def wait(condition, seconds):
        start = time.monotonic()
        while time.monotonic() - start < seconds and not condition():
            yield

    sign_in()
    yield from wait(lambda: app.signed_in_as and not app.busy, 40)
    yield from wait(lambda: len(smb_mounts()) >= 2, 5)
    yield from wait(lambda: files_names() == ["LOPS", "anna"], 5)
    report("signedin")

    # The double unmount: the home share goes from elsewhere while signing out.
    home = next(m for _n, u, m in app.our_mounts() if m is not None and "anna" in u.split("@")[1])
    home.unmount_with_operation(Gio.MountUnmountFlags.FORCE, None, None, lambda m, r: None)
    app.sign_out()
    yield from wait(lambda: not app.busy and not app.signed_in_as, 15)
    yield from wait(lambda: False, 2)
    report("double")
    if app.alert is not None:
        app.alert.force_close()
        app.alert = None

    sign_in()
    yield from wait(lambda: app.signed_in_as and not app.busy, 40)
    uri = next(u for _n, u in app.mounted if "tausch" in u)
    stream = Gio.File.new_for_uri(uri + "/open.txt").replace(None, False, Gio.FileCreateFlags.NONE, None)
    stream.write_all(b"unsaved", None)
    held.append(stream)     # kept open, as an editor does

    # Right after "Meine Dateien" reacts to the lock, the same mounts are
    # unmounted once more from elsewhere: gone already for one of the two.
    def unmount_too(proxy, changed, _invalidated):
        if "DrivesLocked" in changed.keys() and proxy.get_cached_property("DrivesLocked").unpack():
            for mount in Gio.VolumeMonitor.get().get_mounts():
                if mount.get_root().get_uri_scheme() == "smb":
                    mount.unmount_with_operation(Gio.MountUnmountFlags.FORCE, None, None, lambda m, r: None)

    app.classroom.connect("g-properties-changed", unmount_too)
    report("open")
    yield from wait(lambda: app.drives_locked, 60)
    yield from wait(lambda: not smb_mounts() and not app.signed_in_as, 15)
    yield from wait(lambda: False, 3)
    report("locked")
    yield from wait(lambda: not app.drives_locked, 60)
    yield from wait(lambda: False, 1)
    sign_in()
    yield from wait(lambda: app.signed_in_as and not app.busy, 40)
    yield from wait(lambda: len(smb_mounts()) >= 2, 5)
    yield from wait(lambda: files_names() == ["LOPS", "anna"], 5)
    report("again")

    # Unmounted elsewhere (as "Aushängen" in Files does): the drive leaves
    # the menu and the volume monitor, the other one stays.
    tausch = next(u for _n, u in app.mounted if "tausch" in u)
    subprocess.Popen(["gio", "mount", "-u", tausch])   # another process, as Files
    yield from wait(lambda: len(smb_mounts()) == 1 and len(named()) == 1, 10)
    yield from wait(lambda: False, 2)
    report("external")
    app.sign_out(force=True)
    yield from wait(lambda: not app.signed_in_as, 15)
    app.quit()


runner = steps()


def tick():
    try:
        next(runner)
    except StopIteration:
        return False
    return True


GLib.timeout_add(250, tick)
sys.argv = [sys.argv[0]]
sys.exit(netdrives.main())
