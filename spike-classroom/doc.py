#!/usr/bin/python3
# Classroom spike: stands in for an open, unsaved document of a pupil. A GTK 4
# window with a text and a counter that changes 10 times a second (screen
# damage for the CPU measurement). --fullscreen-after S makes it go
# fullscreen and ask for attention after S seconds (an app that tries to get
# in front of the lock). --title sets the window title.
import argparse
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--title", default="Mein Dokument")
p.add_argument("--fullscreen-after", type=int, default=0)
p.add_argument("--static", action="store_true")
a = p.parse_args()

app = Gtk.Application(application_id=None)


def activate(app):
    w = Gtk.ApplicationWindow(application=app, title=a.title)
    w.set_default_size(900, 500)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
    text = Gtk.Label(label=f"{a.title}: ungespeicherter Text 12345")
    text.add_css_class("title-1")
    counter = Gtk.Label(label="0")
    counter.add_css_class("title-1")
    box.append(text)
    box.append(counter)
    w.set_child(box)
    w.present()
    n = [0]

    def tick():
        n[0] += 1
        counter.set_label(str(n[0]))
        return True

    if not a.static:
        GLib.timeout_add(100, tick)
    if a.fullscreen_after:
        def go():
            print("going fullscreen and presenting", flush=True)
            w.fullscreen()
            w.present()
            return False
        GLib.timeout_add_seconds(a.fullscreen_after, go)


app.connect("activate", activate)
sys.exit(app.run([]))
