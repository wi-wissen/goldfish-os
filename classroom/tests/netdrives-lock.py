#!/usr/bin/python3
"""TEST ONLY (stage2-checks.sh): runs "Meine Dateien" (a copy of
netdrives/goldfish-netdrives with its own configuration, PROGRAM) as schule
and, while the classroom management has locked the drives, tries to sign
in; prints "refused: <the text the window shows>" once, and whether the
inputs are off with the reason above them.

    netdrives-lock.py PROGRAM
"""

import importlib.machinery
import importlib.util
import sys

from gi.repository import Gio, GLib

loader = importlib.machinery.SourceFileLoader("netdrives", sys.argv[1])
spec = importlib.util.spec_from_loader("netdrives", loader)
netdrives = importlib.util.module_from_spec(spec)
loader.exec_module(netdrives)
tried = []


def poll():
    app = Gio.Application.get_default()
    if app is None or getattr(app, "window", None) is None:
        return True
    if app.drives_locked and not tried:
        tried.append(True)
        app.user_row.set_text("anna")
        app.password_row.set_text("secret")
        app.sign_in()
        label = app.error_label.get_label() if app.error_label.get_visible() else ""
        print(f"refused: {label}", flush=True)
        # The inputs are off and the reason stands above them.
        off = not any(w.get_sensitive() for w in (app.user_row, app.password_row, app.sign_in_button))
        reason = app.locked_label.get_label() if app.locked_label.get_visible() else ""
        print(f"inputs off: {off}; reason above: {reason}", flush=True)
    return True


GLib.timeout_add(300, poll)
sys.argv = [sys.argv[0]]
sys.exit(netdrives.main())
