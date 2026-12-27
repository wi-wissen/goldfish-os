"""The app Klassenraum (goldfish-classroom): the dialog "Apps einschränken"
for tablets with Android (goldfish_classroom_room.py). The teacher chooses
what stays and for how long: the start page as the school has made it, one of
the school's lists by its name, or single apps and websites. What can be
chosen is what the tablets say ("kiosk_offers" and "kiosk_apps" of their
state, goldfish_classroom.py); a tablet that does not have a chosen app gets
the others. Goldfish OS cannot do this; its devices are not offered it.
Apps and websites are in one list: for the teacher they are the same. Their
icons come from the tablets (goldfish_classroom_room.py asks for them).
"""

import sys

from gi.repository import Adw, Gdk, GLib, Gtk

sys.path.insert(0, "/usr/lib/goldfish")
import goldfish_classroom as gc  # noqa: E402
from goldfish_common import tr  # noqa: E402

MINUTES = (15, 30, 45, 60, 90, 120)
DEFAULT = 60


def icon_texture(pixels):
    """An icon of a tablet (gc.kiosk_icon())."""
    return Gdk.MemoryTexture.new(gc.ICON_SIZE, gc.ICON_SIZE, Gdk.MemoryFormat.R8G8B8A8, GLib.Bytes.new(pixels), gc.ICON_SIZE * 4)


def home_name():
    return tr("Start page only", "Nur Startseite")


def in_force(device):
    """What DEVICE is restricted to, as words for the teacher; "" for nothing."""
    if device.kiosk_home:
        return home_name()
    if device.kiosk_set:
        return device.kiosk_set
    names = [device.kiosk_apps.get(package, package) for package in device.kiosk]
    return ", ".join(names + [device.kiosk_offers["pages"].get(address, address) for address in device.kiosk_addresses])


def gaps(device):
    """What of its blocks DEVICE cannot enforce, as words for the teacher; "" for nothing."""
    known = {"files": tr("apps may reach files, because the file app cannot be stopped",
                         "Apps kommen vielleicht an Dateien, weil sich die Datei-App nicht anhalten lässt")}
    words = dict.fromkeys(known.get(reason, tr("the tablet gives no reason we know", "der Grund steht auf dem Tablet"))
                          for reason in device.incomplete)
    return ", ".join(words)


class Dialog(Adw.Dialog):
    """START is called with the devices, what stays (the keys of the command
    "kiosk") and the minutes. ICONS: what is known already, {package or
    address: texture}; add_icon() adds one that comes later."""

    def __init__(self, devices, start, icons=None):
        super().__init__(title=tr("Restrict apps", "Apps einschränken"), content_width=440, content_height=560)
        self.devices, self.start = devices, start
        header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        cancel = Gtk.Button(label=tr("Cancel", "Abbrechen"))
        cancel.connect("clicked", lambda _b: self.close())
        header.pack_start(cancel)
        self.button = Gtk.Button(label=tr("Start", "Starten"), css_classes=["suggested-action"])
        self.button.connect("clicked", self.on_start)
        header.pack_end(self.button)
        page = Adw.PreferencesPage()

        # One of these: the start page, a list of the school, an own choice (None).
        self.choices = []
        group = Adw.PreferencesGroup(title=tr("Only this can be opened", "Nur das lässt sich öffnen"))
        offers = [({"home": True}, home_name(), [d for d in devices if d.kiosk_offers["home"]])]
        for name in dict.fromkeys(name for d in devices for name in d.kiosk_offers["sets"]):
            offers.append(({"set": name}, name, [d for d in devices if name in d.kiosk_offers["sets"]]))
        for what, title, having in offers:
            if having:
                some = tr("On {} of {} tablets", "Auf {} von {} Tablets").format(len(having), len(devices))
                self.add_choice(group, what, title, some if len(having) < len(devices) else "")
        if self.choices:
            self.add_choice(group, None, tr("Own choice", "Eigene Auswahl"), "")
            page.add(group)

        # The own choice: apps and websites in one list, by name.
        names, pages = {}, {}
        for device in devices:
            for package, name in device.kiosk_apps.items():
                names.setdefault(package, name)
            for address, name in device.kiosk_offers["pages"].items():
                pages.setdefault(address, name)
        # In force already on all of them: chosen.
        active = set.intersection(*({*d.kiosk, *d.kiosk_addresses} for d in devices)) if devices else set()
        self.own = Adw.PreferencesGroup(title=tr("Own choice", "Eigene Auswahl") if self.choices
                                        else tr("Only these apps and websites", "Nur diese Apps und Websites"))
        self.checks = {"packages": {}, "addresses": {}}
        self.icons = {}
        entries = [("packages", key, name) for key, name in names.items()] + [("addresses", key, name) for key, name in pages.items()]
        for kind, key, name in sorted(entries, key=lambda entry: entry[2].casefold()):
            check = Gtk.CheckButton(valign=Gtk.Align.CENTER, active=key in active)
            check.connect("toggled", lambda _c: self.update())
            row = Adw.ActionRow(title=name, activatable_widget=check, use_markup=False)
            # Without an icon the first letter of the name.
            self.icons[key] = Adw.Avatar(size=32, text=name, show_initials=True, custom_image=(icons or {}).get(key))
            row.add_prefix(self.icons[key])
            row.add_prefix(check)
            self.own.add(row)
            self.checks[kind][key] = check
        if not names and not pages:
            self.own.set_description(tr("The tablets offer no apps for this.", "Die Tablets bieten dafür keine Apps an."))
        page.add(self.own)
        # Said where it is decided. A tablet without this app among its offers knows no such rule.
        self.hint = Adw.PreferencesGroup(description=tr(
            "Without “My Files” the apps cannot open or save files.", "Ohne „Meine Dateien“ können die Apps keine Dateien öffnen oder speichern."))
        page.add(self.hint)

        time = Adw.PreferencesGroup()
        self.minutes = Adw.ComboRow(title=tr("Ends after", "Endet nach"), model=Gtk.StringList.new(
            [tr("{} minutes", "{} Minuten").format(minutes) for minutes in MINUTES]))
        self.minutes.set_selected(MINUTES.index(DEFAULT))
        time.add(self.minutes)
        page.add(time)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(header)
        self.set_child(view)
        if self.choices:
            self.choices[0][1].set_active(True)
        self.update()

    def add_choice(self, group, what, title, subtitle):
        check = Gtk.CheckButton(valign=Gtk.Align.CENTER, group=self.choices[0][1] if self.choices else None)
        check.connect("toggled", lambda _c: self.update())
        row = Adw.ActionRow(title=title, subtitle=subtitle, activatable_widget=check, use_markup=False)
        row.add_prefix(check)
        group.add(row)
        self.choices.append((what, check))

    def add_icon(self, key, texture):
        if key in self.icons:
            self.icons[key].set_custom_image(texture)

    def chosen(self):
        """The keys of the command, or None while nothing is chosen."""
        for what, check in self.choices:
            if what and check.get_active():
                return what
        own = {kind: [key for key, check in checks.items() if check.get_active()] for kind, checks in self.checks.items()}
        return own if any(own.values()) else None

    def update(self):
        own = not self.choices or self.choices[-1][1].get_active()
        self.own.set_visible(own)
        files = self.checks["packages"].get(gc.TABLET_FILES)
        self.hint.set_visible(own and files is not None and not files.get_active())
        self.button.set_sensitive(self.chosen() is not None)

    def on_start(self, _button):
        self.start(self.devices, self.chosen(), MINUTES[self.minutes.get_selected()])
        self.close()

    def test_start(self, title=""):
        """TEST ONLY: chooses the start page ("home"), a list by its name, a
        single website by its address, or the first app and website ("") and
        starts."""
        website = self.checks["addresses"].get(title)
        if website:
            for checks in self.checks.values():
                for check in checks.values():
                    check.set_active(check is website)
            title = None
        for what, check in self.choices:
            if what == ({"home": True} if title == "home" else {"set": title} if title else None):
                check.set_active(True)
        if title == "":
            for checks in self.checks.values():
                for check in list(checks.values())[:1]:
                    check.set_active(True)
        self.button.emit("clicked")
