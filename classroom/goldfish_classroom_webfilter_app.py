"""The app Klassenraum (goldfish-classroom): the settings of the web filter,
opened with the gear beside its switch. Used by RoomControls
(goldfish_classroom_room.py). What is set applies at once, also on devices
where the filter is on, and stays on this device
(goldfish_classroom_webfilter.py)."""

import sys

from gi.repository import Adw, Gtk

sys.path.insert(0, "/usr/lib/goldfish")
import goldfish_classroom_webfilter as webfilter  # noqa: E402
from goldfish_common import tr  # noqa: E402

MODES = (("block", ("Block pages", "Seiten sperren"),
          ("Everything else stays open", "Alles andere bleibt offen")),
         ("allow", ("Allow only certain pages", "Nur bestimmte Seiten erlauben"),
          ("Everything else is blocked", "Alles andere ist gesperrt")))
CATEGORIES = (("ai", ("AI", "KI"),
               ("Chatbots, AI search, homework helpers", "Chatbots, KI-Suche, Hausaufgabenhilfen")),
              ("games", ("Games", "Spiele"),
               ("Game portals and platforms", "Spieleportale und Spieleplattformen")))
LISTS = {"block": ("Further blocked pages", "Weitere gesperrte Seiten"),
         "allow": ("Allowed pages", "Erlaubte Seiten")}


def t(pair):
    return tr(*pair)


def summary(settings):
    """What applies while the filter is on, in a few words."""
    if settings["mode"] == "allow":
        number = len(settings["allow"])
        return tr("Only 1 page allowed", "Nur 1 Seite erlaubt") if number == 1 else \
            tr("Only {} pages allowed", "Nur {} Seiten erlaubt").format(number)
    parts = [t(label) for key, label, _sub in CATEGORIES if key in settings["categories"]]
    number = len(settings["block"])
    if number:
        parts.append(tr("1 page", "1 Seite") if number == 1 else tr("{} pages", "{} Seiten").format(number))
    return ", ".join(parts) or tr("Nothing selected", "Nichts ausgewählt")


def gear(on_clicked):
    """The button that opens the settings."""
    label = tr("Set up the web filter", "Webfilter einstellen")
    button = Gtk.Button(icon_name="emblem-system-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                        tooltip_text=label)
    button.update_property([Gtk.AccessibleProperty.LABEL], [label])
    button.connect("clicked", lambda _b: on_clicked())
    return button


class Dialog(Adw.Dialog):
    """CHANGED is called with the new settings after every change."""

    def __init__(self, settings, changed):
        super().__init__(title=tr("Web filter", "Webfilter"), content_width=440, content_height=680)
        self.settings = {key: list(value) if isinstance(value, list) else value for key, value in settings.items()}
        self.changed = changed
        self.updating = True
        page = Adw.PreferencesPage()

        modes = Adw.PreferencesGroup()
        self.modes = {}
        first = None
        for mode, title, subtitle in MODES:
            check = Gtk.CheckButton(valign=Gtk.Align.CENTER, group=first)
            first = first or check
            check.connect("toggled", self.on_mode, mode)
            row = Adw.ActionRow(title=t(title), subtitle=t(subtitle), activatable_widget=check)
            row.add_prefix(check)
            modes.add(row)
            self.modes[mode] = check
        page.add(modes)

        self.categories = Adw.PreferencesGroup(title=tr("Categories", "Kategorien"))
        self.switches = {}
        for key, title, subtitle in CATEGORIES:
            row = Adw.SwitchRow(title=t(title), subtitle=t(subtitle), active=key in self.settings["categories"])
            row.connect("notify::active", self.on_category, key)
            self.categories.add(row)
            self.switches[key] = row
        page.add(self.categories)

        self.groups, self.rows, self.entries = {}, {"block": {}, "allow": {}}, {}
        for key, title in LISTS.items():
            group = Adw.PreferencesGroup(title=t(title))
            entry = Adw.EntryRow(title=tr("Add a page, such as example.org", "Seite hinzufügen, etwa example.org"),
                                 show_apply_button=True, input_purpose=Gtk.InputPurpose.URL)
            entry.connect("apply", self.on_add, key)
            entry.connect("changed", lambda row: row.remove_css_class("error"))
            group.add(entry)
            self.groups[key], self.entries[key] = group, entry
            for site in self.settings[key]:
                self.add_row(key, site)
            page.add(group)

        self.modes[self.settings["mode"]].set_active(True)
        self.show_mode()
        self.updating = False
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)

    def show_mode(self):
        block = self.settings["mode"] == "block"
        self.categories.set_visible(block)
        self.groups["block"].set_visible(block)
        self.groups["allow"].set_visible(not block)

    def add_row(self, key, site):
        """A row for SITE, above the entry for the next one."""
        group, entry = self.groups[key], self.entries[key]
        row = Adw.ActionRow(title=webfilter.shown(site), use_markup=False)
        remove = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                            tooltip_text=tr("Remove", "Entfernen"))
        remove.connect("clicked", lambda _b: self.on_remove(key, site))
        row.add_suffix(remove)
        group.remove(entry)
        group.add(row)
        group.add(entry)
        self.rows[key][site] = row

    def on_mode(self, check, mode):
        if not self.updating and check.get_active():
            self.settings["mode"] = mode
            self.show_mode()
            self.changed(self.settings)

    def on_category(self, _row, _param, _key):
        if not self.updating:
            self.settings["categories"] = [key for key, row in self.switches.items() if row.get_active()]
            self.changed(self.settings)

    def on_add(self, entry, key):
        site = webfilter.site(entry.get_text())
        if site is None or len(self.settings[key]) >= webfilter.MAX_SITES:
            entry.add_css_class("error")
            return
        if site not in self.settings[key]:
            self.settings[key].append(site)
            self.add_row(key, site)
            self.changed(self.settings)
        entry.set_text("")
        entry.grab_focus()

    def on_remove(self, key, site):
        self.settings[key].remove(site)
        self.groups[key].remove(self.rows[key].pop(site))
        self.changed(self.settings)
