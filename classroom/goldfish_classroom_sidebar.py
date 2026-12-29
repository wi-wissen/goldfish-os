"""The app Klassenraum (goldfish-classroom): the pane "Alle Geräte" at the
right of the tiles, a utility pane in the sense of the GNOME HIG (an
Adw.OverlaySplitView with its sidebar at the end). Used by the window
(ClassroomWindow, attribute "sidebar"). Added on 19 Dec 2026 (the
maintainer's decision): it shows for the whole room at all times what is
switched on.

    Sperren          switch rows Bildschirme, Internet, Webfilter (what it does as
                     subtitle, a gear for its settings), Netzlaufwerke, LocalSend, USB-Sticks, Mediengeräte (goldfish_classroom_room.py
                     sets the room; "N von M" beside the switch while devices
                     differ from it, see RoomControls.count)
    Zeigen           Zeigen als (Vollbild, Fenster), Bildschirm zeigen; while
                     the screen is shown only Zeigen beenden
    Meldungen        Alle Meldungen entfernen
    Gerätesteuerung  Alle Geräte einschalten, neu starten, ausschalten
    Tablets          Apps einschränken, Einschränkung beenden, Alle Tablets zurücksetzen (only
                     while the room has a tablet with Android)

The header's toggle button shows and hides the pane. While it is hidden,
or the window is too narrow for the tiles beside it (a breakpoint), the
header has the menu button "Geräte" with the same entries instead
(RoomControls.devices_button). The pane never lies over the tiles: it is
never "collapsed", only hidden.
"""

import json
import os
import sys

from gi.repository import Adw, GLib, Gtk

sys.path.insert(0, "/usr/lib/goldfish")
import goldfish_classroom as gc  # noqa: E402
import goldfish_classroom_room as room_controls  # noqa: E402
import goldfish_classroom_webfilter_app as webfilter_app  # noqa: E402
from goldfish_common import tr  # noqa: E402

# The rows of "Sperren": key of goldfish_classroom_room.REAPPLY, label.
LOCK_ROWS = (("locked", ("Screens", "Bildschirme")),
             ("internet", ("Internet", "Internet")),
             ("webfilter", ("Web filter", "Webfilter")),
             ("drives", ("Network drives", "Netzlaufwerke")),
             ("localsend", ("LocalSend", "LocalSend")),
             ("storage", ("USB sticks", "USB-Sticks")),
             ("media", ("Media devices", "Mediengeräte")))
FULLSCREEN, WINDOW = gc.SHOW_MODES
SHOW_AS = ((FULLSCREEN, ("Full screen", "Vollbild")), (WINDOW, ("Window", "Fenster")))
# Narrower than this (tiles and pane), the pane is hidden and "Geräte" is back.
NARROW = "max-width: 880sp"


def mode_file():
    """Where "Zeigen als" is kept for the session (the runtime directory
    goes with the session)."""
    return os.path.join(GLib.get_user_runtime_dir(), "goldfish-classroom-show-as")


def load_mode():
    try:
        with open(mode_file(), encoding="utf-8") as f:
            mode = f.read().strip()
    except OSError:
        return FULLSCREEN
    return mode if mode in gc.SHOW_MODES else FULLSCREEN


class Sidebar:
    def __init__(self, window):
        self.window = window
        self.updating = False
        self.refresh_id = 0
        self.narrow = False
        self.switches = {}
        self.counts = {}

        page = Adw.PreferencesPage()
        locks = Adw.PreferencesGroup(title=tr("Lock", "Sperren"))
        for key, label in LOCK_ROWS:
            # An action row with a switch rather than Adw.SwitchRow: the
            # count goes in front of the switch, and Adw.SwitchRow puts
            # further suffixes behind its own.
            row = Adw.ActionRow(title=tr(*label))
            count = Gtk.Label(css_classes=["dim-label", "numeric"], visible=False)
            switch = Gtk.Switch(valign=Gtk.Align.CENTER)
            switch.connect("notify::active", self.on_switch, key)
            row.add_suffix(count)
            if key == "webfilter":
                self.webfilter = row
                row.add_suffix(webfilter_app.gear(lambda: self.window.controls.open_webfilter()))
            row.add_suffix(switch)
            row.set_activatable_widget(switch)
            locks.add(row)
            self.switches[key] = switch
            self.counts[key] = count
        page.add(locks)

        show = Adw.PreferencesGroup(title=tr("Show", "Zeigen"))
        self.show_as = Adw.ComboRow(title=tr("Show as", "Zeigen als"),
                                    model=Gtk.StringList.new([tr(*label) for _mode, label in SHOW_AS]))
        self.show_as.set_selected([mode for mode, _label in SHOW_AS].index(load_mode()))
        self.show_as.connect("notify::selected", self.on_show_as)
        self.show_start = Adw.ButtonRow(title=tr("Show screen", "Bildschirm zeigen"))
        self.show_start.connect("activated", lambda _r: self.window.activate_action(f"win.show-{self.mode()}"))
        self.show_end = Adw.ButtonRow(title=tr("Stop showing", "Zeigen beenden"), action_name="win.show-end")
        # add_css_class, not css_classes=: that would replace the row's own classes.
        self.show_end.add_css_class("destructive-action")
        for row in (self.show_as, self.show_start, self.show_end):
            show.add(row)
        page.add(show)

        signs = Adw.PreferencesGroup(title=tr("Signs", "Meldungen"))
        self.clear_signs = Adw.ButtonRow(title=tr("Remove all signs", "Alle Meldungen entfernen"),
                                         action_name="win.clear-signs")
        signs.add(self.clear_signs)
        page.add(signs)

        power = Adw.PreferencesGroup(title=tr("Device control", "Gerätesteuerung"))
        self.power_rows = []
        for action, label, css in (("wake-all", ("Switch on all devices", "Alle Geräte einschalten"), []),
                                   ("reboot-all", ("Restart all devices", "Alle Geräte neu starten"), []),
                                   ("poweroff-all", ("Switch off all devices", "Alle Geräte ausschalten"),
                                    ["destructive-action"])):
            row = Adw.ButtonRow(title=tr(*label), action_name=f"win.{action}")
            for name in css:
                row.add_css_class(name)
            power.add(row)
            self.power_rows.append(row)
        page.add(power)

        # Only while the room has a tablet with Android.
        self.tablets = Adw.PreferencesGroup(title=tr("Tablets", "Tablets"), visible=False)
        for label, action in room_controls.TABLET_ENTRIES:
            row = Adw.ButtonRow(title=tr(*label), action_name=f"win.{action}")
            if action == "reset-all":
                row.add_css_class("destructive-action")
            self.tablets.add(row)
        page.add(self.tablets)

        header = Adw.HeaderBar(title_widget=Adw.WindowTitle(title=tr("All devices", "Alle Geräte")))
        pane = Adw.ToolbarView(content=page)
        pane.add_top_bar(header)
        self.pane = pane
        self.split = None

    # --- The window's parts ---------------------------------------------------------------

    def wrap(self, content):
        """The split view: CONTENT (the tiles with their header) and the pane."""
        self.split = Adw.OverlaySplitView(content=content, sidebar=self.pane, sidebar_position=Gtk.PackType.END,
                                          collapsed=False, show_sidebar=True, min_sidebar_width=290,
                                          max_sidebar_width=340, sidebar_width_fraction=0.25)
        return self.split

    def toggle_button(self):
        self.toggle = Gtk.ToggleButton(icon_name="sidebar-show-right-symbolic", active=True,
                                       tooltip_text=tr("All devices", "Alle Geräte"))
        self.toggle.connect("toggled", lambda _b: self.update_layout())
        return self.toggle

    def set_narrow(self, narrow):
        self.narrow = narrow
        self.update_layout()

    def shown(self):
        return not self.narrow and self.toggle.get_active()

    def update_layout(self):
        """The pane beside the tiles, or the menu "Geräte" in the header."""
        shown = self.shown()
        self.split.set_show_sidebar(shown)
        self.toggle.set_visible(not self.narrow)
        self.window.controls.button.set_visible(not shown)

    # --- What it shows --------------------------------------------------------------------

    def mode(self):
        return SHOW_AS[self.show_as.get_selected()][0]

    def on_show_as(self, _row, _param):
        try:
            with open(mode_file(), "w", encoding="utf-8") as f:
                f.write(self.mode() + "\n")
        except OSError:
            pass

    def on_switch(self, switch, _param, key):
        if not self.updating:
            self.window.controls.set_room(key, switch.get_active())

    def refresh_soon(self):
        """Many tiles change at once (a state for each device): once."""
        if not self.refresh_id:
            self.refresh_id = GLib.idle_add(self.refresh)

    def refresh(self):
        self.refresh_id = 0
        controls = self.window.controls
        flags = controls.room_flags()
        self.updating = True
        for key, switch in self.switches.items():
            switch.set_active(flags[key])
            count = controls.count(key)
            self.counts[key].set_visible(count is not None)
            if count is not None:
                self.counts[key].set_label(tr("{} of {}", "{} von {}").format(*count))
        self.updating = False
        self.webfilter.set_subtitle(webfilter_app.summary(controls.webfilter))
        self.tablets.set_visible(bool(controls.android))
        shows = self.window.shows
        active = shows.active()
        self.show_as.set_visible(not active)
        self.show_start.set_visible(not active)
        self.show_start.set_sensitive(shows.actions[self.mode()].get_enabled())
        self.show_end.set_visible(active)
        self.clear_signs.set_sensitive(any(d.sign and d.connection == "connected" for d in controls.room_devices()))
        return False

    # --- TEST ONLY ------------------------------------------------------------------------

    def test_state(self):
        def title(row):
            return row.get_title() if row.get_visible() else None
        return {"shown": self.split.get_show_sidebar(), "narrow": self.narrow,
                "toggle": self.toggle.get_visible() and self.toggle.get_active(),
                "devices_button": self.window.controls.button.get_visible(),
                "width": self.pane.get_width(), "content_width": self.split.get_content().get_width(),
                "switches": {key: switch.get_active() for key, switch in self.switches.items()},
                "counts": {key: count.get_label() if count.get_visible() else ""
                           for key, count in self.counts.items()},
                "webfilter": self.webfilter.get_subtitle(), "tablets": self.tablets.get_visible(),
                "show_as": self.mode(),
                "show": [t for t in (title(self.show_as), title(self.show_start), title(self.show_end)) if t],
                "show_start_sensitive": self.show_start.get_sensitive(),
                "clear_signs_sensitive": self.clear_signs.get_sensitive()}

    def test_command(self, words):
        """TEST ONLY: "webfilter-settings" (the gear) or with JSON (without
        spaces) as if set there, "webfilter-close" (its settings), "sidebar on|off", "sidebar-switch KEY on|off",
        "sidebar-show-as fullscreen|window", "sidebar-show" (the button)."""
        if words[:1] == ["webfilter-settings"]:
            if len(words) == 1:
                self.window.controls.open_webfilter()
            else:
                self.window.controls.on_webfilter(json.loads(words[1]))
        elif words == ["webfilter-close"]:
            self.window.controls.webfilter_dialog.close()
        elif words[:1] == ["sidebar"] and len(words) == 2:
            self.toggle.set_active(words[1] == "on")
        elif words[:1] == ["sidebar-switch"] and len(words) == 3 and words[1] in self.switches:
            self.switches[words[1]].set_active(words[2] == "on")
        elif words[:1] == ["sidebar-show-as"] and len(words) == 2 and words[1] in gc.SHOW_MODES:
            self.show_as.set_selected([mode for mode, _label in SHOW_AS].index(words[1]))
        elif words == ["sidebar-show"]:
            self.show_start.emit("activated")
        else:
            return False
        return True
