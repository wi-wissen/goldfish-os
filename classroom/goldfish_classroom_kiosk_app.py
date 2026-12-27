"""The app Klassenraum (goldfish-classroom): the dialog "Kiosk" for tablets
with Android (goldfish_classroom_room.py). The teacher chooses apps and a
time; until then the tablets run only these apps. What can be chosen is what
the tablets say ("kiosk_apps" of their state, goldfish_classroom.py); a
tablet that does not have a chosen app gets the others. Goldfish OS has no
kiosk mode; its devices are not offered this.
"""

import sys

from gi.repository import Adw, Gtk

sys.path.insert(0, "/usr/lib/goldfish")
from goldfish_common import tr  # noqa: E402

MINUTES = (15, 30, 45, 60, 90, 120)
DEFAULT = 60


class Dialog(Adw.Dialog):
    """START is called with the devices, the chosen packages and the minutes."""

    def __init__(self, devices, start):
        super().__init__(title=tr("Kiosk", "Kiosk"), content_width=440, content_height=560)
        self.devices, self.start = devices, start
        header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        cancel = Gtk.Button(label=tr("Cancel", "Abbrechen"))
        cancel.connect("clicked", lambda _b: self.close())
        header.pack_start(cancel)
        self.button = Gtk.Button(label=tr("Start", "Starten"), css_classes=["suggested-action"])
        self.button.connect("clicked", self.on_start)
        header.pack_end(self.button)

        page = Adw.PreferencesPage()
        names = {}
        for device in devices:
            for package, name in device.kiosk_apps.items():
                names.setdefault(package, name)
        # In force already on all of them: chosen.
        active = set.intersection(*(set(d.kiosk) for d in devices)) if devices else set()
        apps = Adw.PreferencesGroup(title=tr("Only these apps", "Nur diese Apps"))
        self.checks = {}
        for package, name in sorted(names.items(), key=lambda item: item[1].casefold()):
            check = Gtk.CheckButton(valign=Gtk.Align.CENTER, active=package in active)
            check.connect("toggled", lambda _c: self.update())
            row = Adw.ActionRow(title=name, activatable_widget=check, use_markup=False)
            row.add_prefix(check)
            apps.add(row)
            self.checks[package] = check
        if not names:
            apps.set_description(tr("The tablets offer no apps for the kiosk.",
                                    "Die Tablets bieten keine Apps für den Kiosk an."))
        page.add(apps)
        time = Adw.PreferencesGroup()
        self.minutes = Adw.ComboRow(title=tr("Ends after", "Endet nach"), model=Gtk.StringList.new(
            [tr("{} minutes", "{} Minuten").format(minutes) for minutes in MINUTES]))
        self.minutes.set_selected(MINUTES.index(DEFAULT))
        time.add(self.minutes)
        page.add(time)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(header)
        self.set_child(view)
        self.update()

    def chosen(self):
        return [package for package, check in self.checks.items() if check.get_active()]

    def update(self):
        self.button.set_sensitive(bool(self.chosen()))

    def on_start(self, _button):
        self.start(self.devices, self.chosen(), MINUTES[self.minutes.get_selected()])
        self.close()

    def test_start(self):
        """TEST ONLY: chooses the first app and starts."""
        next(iter(self.checks.values())).set_active(True)
        self.button.emit("clicked")
