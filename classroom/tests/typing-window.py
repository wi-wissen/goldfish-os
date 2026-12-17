#!/usr/bin/python3
"""TEST ONLY (container-test.sh): a full-screen window in schule's session
with a text field that has the keyboard focus. It writes what it holds to
OUT as JSON whenever something changes: {"text": ..., "clicks": [[x, y], ...]}
(x, y of left clicks in the window, which covers the screen).

    typing-window.py OUT SECONDS
"""

import json
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

out, seconds = sys.argv[1], float(sys.argv[2])
state = {"text": "", "clicks": []}


def save():
    with open(out + ".new", "w", encoding="utf-8") as f:
        json.dump(state, f)
    import os
    os.replace(out + ".new", out)


Gtk.init()
window = Gtk.Window(title="Typing")
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
entry = Gtk.Entry(margin_top=200, margin_start=200, margin_end=200)
entry.connect("changed", lambda e: (state.update(text=e.get_text()), save()))
box.append(entry)
area = Gtk.DrawingArea(vexpand=True)
box.append(area)
window.set_child(box)
click = Gtk.GestureClick(button=1)
click.connect("pressed", lambda _g, _n, x, y: (state["clicks"].append([round(x), round(y)]), save()))
window.add_controller(click)
window.fullscreen()
window.present()
entry.grab_focus()
save()
loop = GLib.MainLoop()
window.connect("close-request", lambda _w: loop.quit())
GLib.timeout_add(int(seconds * 1000), loop.quit)
loop.run()
