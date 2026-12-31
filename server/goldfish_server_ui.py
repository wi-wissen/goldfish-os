"""The pages of the app "Schulserver" for accounts, groups, folders and
storage (stage S4 of the school server), and its teacher mode. Used by
server/goldfish-server-app; GTK 4 and libadwaita, German texts (the app's
users are the school's admin and teachers).

Every page asks through ASK(request) -> answer, the app's channel to the
root helper (admin mode) or to the device's sign-in helper (teacher mode);
the server decides what is allowed.
"""

import base64
import csv
import io
import os
import subprocess
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

import goldfish_free_apps as free_apps  # noqa: E402
import goldfish_server_rekey as rekey  # noqa: E402
from goldfish_server import csv_cell  # noqa: E402
from goldfish_common import tr  # noqa: E402

ROLE_NAMES = {"pupil": "Schüler:in", "teacher": "Lehrer:in", "admin": "Admin"}
ROLE_ORDER = ("pupil", "teacher", "admin")
WRITE_NAMES = {"all": "alle", "teachers": "nur Lehrer:innen"}


KIND_NAMES = {"class": "Klasse", "group": "Gruppe"}


def size_text(value):
    """Bytes as "0,6 GB", "412 GB", "120 MB" (decimal units, German comma)."""
    value = float(value or 0)
    for unit, factor in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6), ("kB", 1e3)):
        if value >= factor:
            number = value / factor
            text = f"{number:.1f}" if number < 10 else f"{number:.0f}"
            return f"{text.replace('.', ',')} {unit}"
    return f"{int(value)} B"


def background(work, done):
    """WORK() in a thread, then DONE(result) in the main loop."""
    def run():
        try:
            result = work()
        except (OSError, ValueError) as error:
            result = {"error": str(error)}
        GLib.idle_add(lambda: (done(result), GLib.SOURCE_REMOVE)[1])
    threading.Thread(target=run, daemon=True).start()


def badge(text, grey=False):
    label = Gtk.Label(label=text)
    label.add_css_class("goldfish-badge")
    if grey:
        label.add_css_class("grey")
    return label


def two_lines(title, subtitle):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    top = Gtk.Label(label=title, xalign=0, ellipsize=Pango.EllipsizeMode.END)
    bottom = Gtk.Label(label=subtitle, xalign=0, ellipsize=Pango.EllipsizeMode.END)
    bottom.add_css_class("dim-label")
    box.append(top)
    box.append(bottom)
    return box


def password_dialog(parent, display_name, password, expires=True):
    """"Neues Passwort für …": the first password, said aloud to the person."""
    dialog = Adw.AlertDialog(heading=f"Neues Passwort für {display_name}",
                             body="Gilt für eine Anmeldung, bis heute Mitternacht." if expires
                             else "Gilt für die erste Anmeldung.")
    word = Gtk.Label(label=password, selectable=True)
    word.add_css_class("title-1")
    dialog.set_extra_child(word)
    dialog.add_response("done", "Fertig")
    dialog.set_response_appearance("done", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_default_response("done")
    dialog.set_close_response("done")
    dialog.present(parent)
    return dialog


def error_toast(page, answer):
    page.toast(answer.get("error") or "Unbekannter Fehler")


class Item(GObject.Object):
    def __init__(self, data):
        super().__init__()
        self.data = data


class Page(Gtk.Box):
    """A page with its own header bar and the banner of the full disk."""

    title = ""

    def __init__(self, window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.window = window
        self.header = Adw.HeaderBar(title_widget=Adw.WindowTitle(title=self.title))
        self.banner = Adw.Banner(title="Speicher fast voll – alle Ordner sind nur noch lesbar")
        self.banner.add_css_class("error")
        view = Adw.ToolbarView()
        view.add_top_bar(self.header)
        view.add_top_bar(self.banner)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, vexpand=True)
        view.set_content(self.body)
        self.append(view)
        view.set_vexpand(True)
        self.report = {}

    def ask(self, request, done):
        background(lambda: self.window.ask(request), done)

    def toast(self, text):
        self.window.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text)))

    def status(self, status):
        self.banner.set_revealed(bool(status.get("read_only")))
        self.window.sidebar_counts(status)

    def refresh(self):
        pass


# --- Konten -----------------------------------------------------------------------------

class RekeyDialog(Adw.Dialog):
    """After a lost device: the school's secrets to set anew, one row each
    (goldfish_server_rekey.STEPS), with a tick once this server has another
    one. The dialog asks again every few seconds while it is open."""

    SETUP = "/usr/bin/goldfish-device-setup"

    def __init__(self, window, state, changed):
        super().__init__(title=tr("Set the keys anew", "Schlüssel neu setzen"), content_width=560)
        self.window, self.changed, self.open = window, changed, True
        names = ", ".join(n for n in state["devices"] if n)
        self.group = Adw.PreferencesGroup(description=GLib.markup_escape_text(tr(
            f"{names} knew these keys of the school. Set them anew in this order.",
            f"{names} kannte diese Schlüssel der Schule. In dieser Reihenfolge neu setzen.")))
        self.rows = {}
        for step, page, title, text in rekey.STEPS:
            if step not in [s["id"] for s in state["steps"]]:
                continue
            row = Adw.ActionRow(title=tr(*title), subtitle=tr(*text), use_markup=False, subtitle_lines=0)
            row.tick = Gtk.Image(icon_name="object-select-symbolic", css_classes=["success"],
                                 tooltip_text=tr("Set anew", "Neu gesetzt"))
            row.button = Gtk.Button(label=tr("Open", "Öffnen"), valign=Gtk.Align.CENTER)
            row.button.connect("clicked", self.open_setup, page)
            row.add_suffix(row.tick)
            row.add_suffix(row.button)
            self.group.add(row)
            self.rows[step] = row
        self.hint = Gtk.Label(wrap=True, xalign=0, margin_top=12, css_classes=["dim-label"])
        self.end = Gtk.Button(halign=Gtk.Align.CENTER, margin_top=18, css_classes=["pill"])
        self.end.connect("clicked", self.finish)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for widget in (self.group, self.hint, self.end):
            box.append(widget)
        view = Adw.ToolbarView(content=Gtk.ScrolledWindow(
            child=Adw.Clamp(child=box, margin_top=12, margin_bottom=24, margin_start=12, margin_end=12),
            hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True))
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
        self.connect("closed", lambda _d: setattr(self, "open", False))
        self.show(state)
        GLib.timeout_add_seconds(3, self.poll)

    def show(self, state):
        done = {s["id"]: s["done"] for s in state["steps"]}
        for step, row in self.rows.items():
            row.tick.set_visible(done.get(step, True))
            row.button.set_visible(not done.get(step, True))
        self.hint.set_label(
            tr("Paired devices fetch the new values at their next start or update check. A device that does not "
               "come into the network gets them from the stick.",
               "Verbundene Geräte holen die neuen Werte beim nächsten Start oder bei der nächsten Update-Suche. "
               "Geräte, die nicht ins Netz kommen, bekommen sie vom Stick.") if state["distribute"] else
            tr("This server does not hand out its settings: apply the new values on every device from the stick, "
               "or switch it on in Device setup, page Server.",
               "Dieser Server verteilt seine Einstellungen nicht: Die neuen Werte an jedem Gerät vom Stick "
               "übernehmen oder das Verteilen in der Geräte-Einrichtung einschalten, Seite Server."))
        complete = all(done.values())
        self.end.set_label(tr("Done", "Fertig") if complete else tr("Do not show again", "Nicht mehr anzeigen"))
        (self.end.add_css_class if complete else self.end.remove_css_class)("suggested-action")

    def poll(self):
        def shown(state):
            if self.open and state.get("active"):
                self.show(state)
                self.changed(state)
        if self.open:
            background(lambda: self.window.ask({"command": "rekey"}), shown)
        return self.open

    def open_setup(self, _button, page):
        try:
            subprocess.Popen([self.SETUP, "--page", page])
        except OSError as error:
            self.window.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(str(error))))

    def finish(self, _button):
        background(lambda: self.window.ask({"command": "rekey_finish"}), lambda _answer: self.changed({}))
        self.close()


class AccountsPage(Page):
    title = "Konten"

    def __init__(self, window):
        super().__init__(window)
        self.accounts, self.groups, self.selected = [], [], None
        self.usage = {}
        create = Gtk.Button(child=Adw.ButtonContent(icon_name="list-add-symbolic", label="Konto anlegen"))
        create.add_css_class("suggested-action")
        create.connect("clicked", lambda _b: self.create_dialog())
        importing = Gtk.Button(child=Adw.ButtonContent(icon_name="document-open-symbolic", label="Importieren"))
        importing.connect("clicked", lambda _b: ImportDialog(self).present(self.window))
        self.header.pack_start(create)
        self.header.pack_start(importing)
        menu = Gio.Menu()
        menu.append("Als CSV exportieren", "win.accounts-export")
        menu.append("Muster für Benutzernamen …", "win.accounts-pattern")
        self.header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                            tooltip_text="Menü"))
        passwords = Gtk.Button(child=Adw.ButtonContent(icon_name="view-list-symbolic", label="Passwortliste"))
        passwords.connect("clicked", lambda _b: PasswordListDialog(self).present(self.window))
        self.header.pack_end(passwords)
        for name, handler in (("accounts-export", self.export), ("accounts-pattern", self.pattern_dialog)):
            action = Gio.SimpleAction(name=name)
            action.connect("activate", lambda _a, _p, h=handler: h())
            window.add_action(action)

        self.search = Gtk.SearchEntry(hexpand=True, placeholder_text="Name, Benutzername, Gruppe …")
        self.search.connect("search-changed", lambda _e: self.filter.changed(Gtk.FilterChange.DIFFERENT))
        self.roles = Gtk.DropDown.new_from_strings(["Alle Rollen"] + [ROLE_NAMES[r] for r in ROLE_ORDER])
        self.roles.connect("notify::selected", lambda *_: self.filter.changed(Gtk.FilterChange.DIFFERENT))
        filters = Gtk.Box(spacing=8, margin_top=8, margin_bottom=8, margin_start=12, margin_end=12)
        filters.append(self.search)
        filters.append(self.roles)

        self.store = Gio.ListStore(item_type=Item)
        self.filter = Gtk.CustomFilter.new(self.matches)
        self.filtered = Gtk.FilterListModel(model=self.store, filter=self.filter)
        self.selection = Gtk.SingleSelection(model=self.filtered, autoselect=False, can_unselect=True)
        self.selection.connect("notify::selected", lambda *_: self.show_details())
        view = Gtk.ColumnView(model=self.selection, show_row_separators=True, vexpand=True)
        view.add_css_class("data-table")
        for key, title, expand in (("name", "Name", True), ("role", "Rolle", False),
                                   ("groups", "Gruppen", True), ("used", "Belegt", False)):
            factory = Gtk.SignalListItemFactory()
            factory.connect("setup", self.setup_cell, key)
            factory.connect("bind", self.bind_cell, key)
            view.append_column(Gtk.ColumnViewColumn(title=title, factory=factory, expand=expand))
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        left.append(filters)
        left.append(Gtk.ScrolledWindow(child=view, vexpand=True))
        self.details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=340, visible=False)
        self.details.add_css_class("view")
        row = Gtk.Box(vexpand=True)
        row.append(left)
        row.append(self.details)
        self.body.append(row)

    @staticmethod
    def setup_cell(_factory, item, key):
        box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        item.set_child(box)

    def bind_cell(self, _factory, item, key):
        account = item.get_item().data
        box = item.get_child()
        while box.get_first_child():
            box.remove(box.get_first_child())
        if key == "name":
            box.append(two_lines(account["display_name"], account["username"]))
            if account.get("locked"):
                box.append(badge("gesperrt"))
        elif key == "role":
            box.append(Gtk.Label(label=ROLE_NAMES[account["role"]], xalign=0))
        elif key == "groups":
            for name in account["groups"]:
                box.append(badge(name, grey=True))
            if not account["groups"]:
                box.append(Gtk.Label(label="–"))
        elif key == "used":
            used = self.usage.get(account["id"])
            box.set_halign(Gtk.Align.END)
            box.append(Gtk.Label(label=size_text(used) if used else "–", xalign=1))

    def matches(self, item):
        account = item.data
        text = self.search.get_text().strip().lower()
        if text and not any(text in s.lower() for s in [account["display_name"], account["username"]]
                            + account["groups"]):
            return False
        role = self.roles.get_selected()
        return not (0 < role <= len(ROLE_ORDER) and account["role"] != ROLE_ORDER[role - 1])

    def refresh(self):
        def loaded(answer):
            if "error" in answer:
                error_toast(self, answer)
                return
            self.accounts, self.groups = answer["accounts"], answer["groups"]
            self.status(answer)
            self.store.remove_all()
            for account in sorted(self.accounts, key=lambda a: (ROLE_ORDER.index(a["role"]),
                                                                a["last_name"].lower(), a["first_name"].lower())):
                self.store.append(Item(account))
            self.select_id(self.selected)
            self.window.page_loaded(self)
        self.ask({"command": "accounts"}, loaded)
        self.ask({"command": "usage"}, self.usage_loaded)

    def usage_loaded(self, answer):
        self.usage = {i["id"]: i["bytes"] for i in answer.get("items", []) if i.get("kind") == "account"}
        self.store.items_changed(0, self.store.get_n_items(), self.store.get_n_items())

    def select_id(self, account_id):
        for position in range(self.filtered.get_n_items()):
            if self.filtered.get_item(position).data["id"] == account_id:
                self.selection.set_selected(position)
                return
        self.selection.set_selected(Gtk.INVALID_LIST_POSITION)
        self.show_details()

    def current(self):
        item = self.selection.get_selected_item()
        return item.data if item else None

    def show_details(self):
        account = self.current()
        self.selected = account["id"] if account else None
        while self.details.get_first_child():
            self.details.remove(self.details.get_first_child())
        self.details.set_visible(account is not None)
        if account is None:
            return
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18, margin_bottom=18,
                      margin_start=18, margin_end=18)
        head = Gtk.Box(spacing=12)
        head.append(Adw.Avatar(size=48, text=account["display_name"], show_initials=True))
        names = two_lines(account["display_name"], account["username"])
        names.get_first_child().add_css_class("title-3")
        head.append(names)
        box.append(head)
        group = Adw.PreferencesGroup()
        role = Adw.ComboRow(title="Rolle", model=Gtk.StringList.new([ROLE_NAMES[r] for r in ROLE_ORDER]))
        role.set_selected(ROLE_ORDER.index(account["role"]))
        role.connect("notify::selected", lambda row, _p: self.update(account, role=ROLE_ORDER[row.get_selected()]))
        group.add(role)
        locked = Adw.SwitchRow(title="Gesperrt", active=account.get("locked", False))
        locked.connect("notify::active", lambda row, _p: self.update(account, locked=row.get_active()))
        groups = Adw.ActionRow(title="Gruppen", subtitle=", ".join(account["groups"]) or "–", activatable=True)
        groups.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
        groups.connect("activated", lambda _r: self.groups_dialog(account))
        group.add(groups)
        group.add(locked)
        used = self.usage.get(account["id"])
        for title, value in (("Belegt", size_text(used) if used is not None else "–"),
                             ("Passwort", {"first": "Erstpasswort", "own": "selbst gewählt"}.get(account["password"], "–"))):
            row = Adw.ActionRow(title=title)
            row.add_suffix(Gtk.Label(label=value, css_classes=["dim-label"]))
            group.add(row)
        box.append(group)
        reset = Gtk.Button(child=Adw.ButtonContent(icon_name="dialog-password-symbolic", label="Passwort neu setzen"))
        reset.connect("clicked", lambda _b: self.reset(account))
        delete = Gtk.Button(label="Konto löschen")
        delete.add_css_class("destructive-action")
        delete.connect("clicked", lambda _b: self.delete(account))
        box.append(reset)
        box.append(delete)
        self.details.append(Gtk.ScrolledWindow(child=box, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))

    def update(self, account, **changes):
        if all(account.get(k) == v for k, v in changes.items()):
            return
        self.ask({"command": "update_account", "id": account["id"], **changes},
                 lambda answer: error_toast(self, answer) if "error" in answer else self.refresh())

    def reset(self, account):
        def done(answer):
            if "error" in answer:
                error_toast(self, answer)
                return
            password_dialog(self.window, answer["display_name"], answer["password"])
            self.report["reset"] = {"username": account["username"], "password": answer["password"]}
            self.refresh()
        self.ask({"command": "reset_password", "id": account["id"]}, done)

    def delete(self, account):
        dialog = Adw.AlertDialog(heading=f"{account['display_name']} löschen?")
        dialog.add_response("cancel", "Abbrechen")
        dialog.add_response("delete", "Löschen")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")

        def response(_d, answer):
            if answer == "delete":
                self.ask({"command": "delete_account", "id": account["id"]},
                         lambda a: error_toast(self, a) if "error" in a else self.refresh())
        dialog.connect("response", response)
        dialog.present(self.window)

    def groups_dialog(self, account):
        """The groups of an account, as switches."""
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup()
        page.add(group)
        switches = {}
        for g in sorted(self.groups, key=lambda g: (g["kind"] != "class", g["name"].lower())):
            row = Adw.SwitchRow(title=g["name"], subtitle="Klasse" if g["kind"] == "class" else "")
            row.set_active(g["id"] in account["group_ids"])
            switches[g["id"]] = row
            group.add(row)
        if not self.groups:
            group.add(Adw.ActionRow(title="Noch keine Gruppen"))
        dialog = Adw.Dialog(title="Gruppen", content_width=360, content_height=480)
        view = Adw.ToolbarView(content=page)
        header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        cancel = Gtk.Button(label="Abbrechen")
        cancel.connect("clicked", lambda _b: dialog.close())
        save = Gtk.Button(label="Speichern")
        save.add_css_class("suggested-action")

        def saved(_b):
            dialog.close()
            self.update(account, groups=[i for i, row in switches.items() if row.get_active()])
        save.connect("clicked", saved)
        header.pack_start(cancel)
        header.pack_end(save)
        view.add_top_bar(header)
        dialog.set_child(view)
        dialog.present(self.window)

    def create_dialog(self):
        dialog = Adw.Dialog(title="Konto anlegen", content_width=400)
        group = Adw.PreferencesGroup()
        first, last = Adw.EntryRow(title="Vorname"), Adw.EntryRow(title="Nachname")
        role = Adw.ComboRow(title="Rolle", model=Gtk.StringList.new([ROLE_NAMES[r] for r in ROLE_ORDER]))
        names = [g["name"] for g in sorted(self.groups, key=lambda g: g["name"].lower())]
        groups = Adw.ComboRow(title="Gruppe", model=Gtk.StringList.new(["–"] + names))
        for row in (first, last, role, groups):
            group.add(row)
        error = Gtk.Label(visible=False, wrap=True, xalign=0)
        error.add_css_class("error")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12, margin_bottom=24,
                      margin_start=24, margin_end=24)
        box.append(group)
        box.append(error)
        header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        cancel = Gtk.Button(label="Abbrechen")
        cancel.connect("clicked", lambda _b: dialog.close())
        create = Gtk.Button(label="Anlegen")
        create.add_css_class("suggested-action")

        def done(answer):
            if "error" in answer:
                error.set_label(answer["error"])
                error.set_visible(True)
                return
            dialog.close()
            password_dialog(self.window, answer["account"]["display_name"], answer["password"], expires=False)
            self.selected = answer["account"]["id"]
            self.refresh()

        def clicked(_b):
            chosen = groups.get_selected()
            self.ask({"command": "create_account", "first_name": first.get_text(), "last_name": last.get_text(),
                      "role": ROLE_ORDER[role.get_selected()],
                      "groups": [names[chosen - 1]] if chosen > 0 else []}, done)
        create.connect("clicked", clicked)
        header.pack_start(cancel)
        header.pack_end(create)
        view = Adw.ToolbarView(content=box)
        view.add_top_bar(header)
        dialog.set_child(view)
        dialog.present(self.window)

    def pattern_dialog(self):
        dialog = Adw.AlertDialog(heading="Muster für Benutzernamen",
                                 body="Platzhalter: {vorname}, {nachname}, {v}")
        entry = Gtk.Entry(text=self.window.status_data.get("pattern", ""))
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", "Abbrechen")
        dialog.add_response("save", "Speichern")
        dialog.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)

        def response(_d, answer):
            if answer == "save":
                self.ask({"command": "set_pattern", "pattern": entry.get_text().strip()},
                         lambda a: error_toast(self, a) if "error" in a else self.window.sidebar_counts(a))
        dialog.connect("response", response)
        dialog.present(self.window)

    def export(self):
        dialog = Gtk.FileDialog(title="Als CSV exportieren", initial_name="konten.csv")

        def chosen(dialog, result):
            try:
                path = dialog.save_finish(result).get_path()
            except GLib.Error:
                return

            def done(answer):
                if "error" in answer:
                    error_toast(self, answer)
                    return
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(answer["csv"])
                self.toast(f"{len(self.accounts)} Konten exportiert.")
            self.ask({"command": "export_csv"}, done)
        dialog.save(self.window, None, chosen)

    def write_report(self):
        rows = [{"name": a["display_name"], "username": a["username"], "role": ROLE_NAMES[a["role"]],
                 "groups": a["groups"], "password": a["password"]}
                for a in (self.filtered.get_item(i).data for i in range(self.filtered.get_n_items()))]
        return dict(self.report, rows=rows, banner=self.banner.get_revealed())


# --- Passwortliste ------------------------------------------------------------------------

def password_csv(rows, separator=";"):
    out = io.StringIO()
    writer = csv.writer(out, delimiter=separator, lineterminator="\r\n")
    writer.writerow(("Gruppe", "Name", "Benutzername", "Erstpasswort"))
    for row in rows:
        writer.writerow(map(csv_cell, (row["group"], row["display_name"], row["username"], row["password"])))
    return out.getvalue()


class PasswordListDialog(Adw.Dialog):
    def __init__(self, page, export=None, pdf=None):
        super().__init__(title="Passwortliste", content_width=760, content_height=620)
        self.page, self.rows, self.export_file, self.pdf_file = page, [], export, pdf
        self.groups = sorted(page.groups, key=lambda g: (g["kind"] != "class", g["name"].lower()))
        header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        close = Gtk.Button(label="Schließen")
        close.connect("clicked", lambda _b: self.close())
        header.pack_start(close)
        printing = Gtk.Button(child=Adw.ButtonContent(icon_name="printer-symbolic", label="Drucken"))
        printing.add_css_class("suggested-action")
        printing.connect("clicked", lambda _b: self.print_list())
        export_button = Gtk.Button(child=Adw.ButtonContent(icon_name="document-save-symbolic",
                                                           label="Als CSV exportieren"))
        export_button.connect("clicked", lambda _b: self.export())
        header.pack_end(printing)
        header.pack_end(export_button)
        group = Adw.PreferencesGroup()
        self.choice = Adw.ComboRow(title="Für", model=Gtk.StringList.new(["Ganze Schule"] + [g["name"] for g in self.groups]))
        self.choice.connect("notify::selected", lambda *_: self.load())
        group.add(self.choice)
        self.count = Gtk.Label(xalign=0)
        self.count.add_css_class("heading")
        self.store = Gio.ListStore(item_type=Item)
        view = Gtk.ColumnView(model=Gtk.NoSelection(model=self.store), show_row_separators=True, vexpand=True)
        view.add_css_class("data-table")
        for key, title in (("display_name", "Name"), ("username", "Benutzername"), ("group", "Gruppe"),
                           ("password", "Erstpasswort")):
            factory = Gtk.SignalListItemFactory()
            factory.connect("setup", lambda _f, item: item.set_child(Gtk.Label(xalign=0)))
            factory.connect("bind", self.bind, key)
            view.append_column(Gtk.ColumnViewColumn(title=title, factory=factory, expand=True))
        frame = Gtk.Frame(child=Gtk.ScrolledWindow(child=view, vexpand=True))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12, margin_bottom=18,
                      margin_start=18, margin_end=18)
        box.append(group)
        box.append(self.count)
        box.append(frame)
        content = Adw.ToolbarView(content=box)
        content.add_top_bar(header)
        self.set_child(content)
        self.load()

    @staticmethod
    def bind(_factory, item, key):
        label = item.get_child()
        label.set_label(item.get_item().data[key])
        if key == "password":
            label.add_css_class("heading")

    def chosen_group(self):
        index = self.choice.get_selected()
        return self.groups[index - 1] if 0 < index <= len(self.groups) else None

    def load(self):
        group = self.chosen_group()

        def loaded(answer):
            if "error" in answer:
                error_toast(self.page, answer)
                return
            self.rows = answer["rows"]
            self.store.remove_all()
            for row in self.rows:
                self.store.append(Item(row))
            self.count.set_label(f"Konten mit Erstpasswort ({answer['with_first']} von {answer['accounts']})")
            if self.export_file:
                self.write_csv(self.export_file)
                self.export_file = None
            if self.pdf_file:
                self.print_list(self.pdf_file)
                self.pdf_file = None
        self.page.ask({"command": "password_list", "group": group["id"] if group else ""}, loaded)

    def write_csv(self, path):
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(password_csv(self.rows))

    def export(self):
        group = self.chosen_group()
        name = f"passwoerter-{group['share']}.csv" if group else "passwoerter-schule.csv"
        dialog = Gtk.FileDialog(title="Als CSV exportieren", initial_name=name)

        def chosen(dialog, result):
            try:
                path = dialog.save_finish(result).get_path()
            except GLib.Error:
                return
            self.write_csv(path)
            self.page.toast(f"{len(self.rows)} Passwörter exportiert.")
        dialog.save(self.page.window, None, chosen)

    def print_list(self, pdf=None):
        """Prints the list (one table, sorted by group), or writes it as PDF."""
        rows = list(self.rows)
        group = self.chosen_group()
        title = f"Erstpasswörter – {group['name']}" if group else "Erstpasswörter – ganze Schule"
        operation = Gtk.PrintOperation(job_name=title, unit=Gtk.Unit.POINTS)
        state = {"per_page": 1}

        def begin(op, context):
            line = 20
            state["per_page"] = max(1, int((context.get_height() - 60) // line))
            op.set_n_pages(max(1, -(-len(rows) // state["per_page"])))

        def draw(_op, context, page_number):
            cr = context.get_cairo_context()
            width = context.get_width()
            layout = context.create_pango_layout()
            layout.set_font_description(Pango.FontDescription.from_string("Sans Bold 13"))
            layout.set_text(title, -1)
            cr.move_to(0, 0)
            gi.require_version("PangoCairo", "1.0")
            from gi.repository import PangoCairo
            PangoCairo.show_layout(cr, layout)
            columns = (("Gruppe", 0.0), ("Name", 0.15), ("Benutzername", 0.5), ("Erstpasswort", 0.78))
            font = Pango.FontDescription.from_string("Sans 10")
            bold = Pango.FontDescription.from_string("Sans Bold 10")
            y = 36
            for text, x in columns:
                layout.set_font_description(bold)
                layout.set_text(text, -1)
                cr.move_to(width * x, y)
                PangoCairo.show_layout(cr, layout)
            start = page_number * state["per_page"]
            for row in rows[start:start + state["per_page"]]:
                y += 20
                for (key, x) in (("group", 0.0), ("display_name", 0.15), ("username", 0.5), ("password", 0.78)):
                    layout.set_font_description(bold if key == "password" else font)
                    layout.set_text(row[key], -1)
                    cr.move_to(width * x, y)
                    PangoCairo.show_layout(cr, layout)
        operation.connect("begin-print", begin)
        operation.connect("draw-page", draw)
        if pdf:
            operation.set_export_filename(pdf)
            operation.run(Gtk.PrintOperationAction.EXPORT, self.page.window)
        else:
            operation.run(Gtk.PrintOperationAction.PRINT_DIALOG, self.page.window)


# --- Import -----------------------------------------------------------------------------

class ImportDialog(Adw.Dialog):
    """"Konten importieren": a CSV file or beste.schule, then the same
    preview (new, changed, no longer in the source) before anything changes.
    The sign-in at beste.schule and the download run in the root helper
    (goldfish_bestschule): the app only opens the address in the browser and
    asks how far it is."""

    KINDS = (("new", "neu", "success"), ("changed", "geändert", "warning"),
             ("missing", "nicht mehr in der Quelle", "error"))

    def __init__(self, page, path=None, beste=None):
        super().__init__(title="Konten importieren", content_width=720, content_height=680)
        self.page, self.text, self.preview = page, None, None
        self.beste_test = beste or {}       # VM test: {"uri_file", "client_id"}
        self.polling = None
        header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        cancel = Gtk.Button(label="Abbrechen")
        cancel.connect("clicked", lambda _b: self.close())
        self.apply_button = Gtk.Button(label="Übernehmen", sensitive=False)
        self.apply_button.add_css_class("suggested-action")
        self.apply_button.connect("clicked", lambda _b: self.apply())
        header.pack_start(cancel)
        header.pack_end(self.apply_button)
        self.source = Adw.ToggleGroup(homogeneous=True)
        self.source.add(Adw.Toggle(name="csv", label="CSV-Datei"))
        self.source.add(Adw.Toggle(name="beste", label="beste.schule"))
        self.source.set_active_name("beste" if beste else "csv")
        self.source.connect("notify::active", lambda *_: self.source_changed())
        self.file_group = Adw.PreferencesGroup()
        self.file_row = Adw.ActionRow(title="CSV-Datei", subtitle="Keine Datei gewählt")
        self.file_row.add_prefix(Gtk.Image(icon_name="text-x-generic-symbolic"))
        choose = Gtk.Button(label="Datei wählen …", valign=Gtk.Align.CENTER)
        choose.connect("clicked", lambda _b: self.choose())
        self.file_row.add_suffix(choose)
        self.file_group.add(self.file_row)
        # beste.schule: the client id only if school.env has none.
        self.beste_group = Adw.PreferencesGroup()
        self.client_row = Adw.EntryRow(title="Client-ID", visible=False)
        self.client_row.connect("changed", lambda _r: self.update_sign_in_button())
        self.beste_row = Adw.ActionRow(title="beste.schule", subtitle="Nicht angemeldet")
        self.beste_row.add_prefix(Gtk.Image(icon_name="goldfish-cloud-import-symbolic"))
        self.spinner = Adw.Spinner(visible=False)
        self.sign_in_button = Gtk.Button(label="Anmelden …", valign=Gtk.Align.CENTER)
        self.sign_in_button.connect("clicked", lambda _b: self.sign_in())
        self.beste_row.add_suffix(self.spinner)
        self.beste_row.add_suffix(self.sign_in_button)
        self.beste_group.add(self.client_row)
        self.beste_group.add(self.beste_row)
        self.error = Gtk.Label(visible=False, wrap=True, xalign=0)
        self.error.add_css_class("error")
        self.cards = Gtk.Box(spacing=12, homogeneous=True, visible=False)
        self.numbers = {}
        for key, text, _style in self.KINDS:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_top=12, margin_bottom=12,
                           margin_start=12, margin_end=12)
            number = Gtk.Label(label="0", xalign=0)
            number.add_css_class("title-2")
            label = Gtk.Label(label=text, xalign=0, ellipsize=Pango.EllipsizeMode.END)
            label.add_css_class("dim-label")
            card.append(number)
            card.append(label)
            frame = Gtk.Frame(child=card)
            frame.add_css_class("card")
            self.numbers[key] = number
            self.cards.append(frame)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, visible=False)
        self.list.add_css_class("boxed-list")
        self.missing_group = Adw.PreferencesGroup(visible=False)
        self.missing = Adw.ComboRow(title="Konten, die nicht mehr in der Quelle sind",
                                    model=Gtk.StringList.new(["behalten", "sperren", "löschen"]))
        self.missing_group.add(self.missing)
        # Groups no longer in the source (beste.schule: all of them in a new
        # school year): kept or deleted, one by one or all at once.
        self.old_groups = Adw.PreferencesGroup(title="Gruppen, die nicht mehr in der Quelle sind", visible=False)
        self.old_rows = []
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12, margin_bottom=18,
                      margin_start=18, margin_end=18)
        for widget in (self.source, self.file_group, self.beste_group, self.error, self.cards, self.list,
                       self.missing_group, self.old_groups):
            box.append(widget)
        # The content scrolls; a shadow at an edge says that there is more beyond it.
        self.scroller = Gtk.ScrolledWindow(child=box, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                           css_classes=["undershoot-top", "undershoot-bottom"])
        view = Adw.ToolbarView(content=self.scroller)
        view.add_top_bar(header)
        self.set_child(view)
        self.connect("closed", lambda _d: self.stop_sign_in())
        self.source_changed()
        self.page.ask({"command": "beste_status"}, self.beste_status)
        if path:
            self.read(path)

    def beste(self):
        return self.source.get_active_name() == "beste"

    def source_changed(self):
        beste = self.beste()
        self.file_group.set_visible(not beste)
        self.beste_group.set_visible(beste)
        self.stop_sign_in()
        self.clear_preview()

    def clear_preview(self):
        self.preview = None
        for widget in (self.error, self.cards, self.list, self.missing_group, self.old_groups):
            widget.set_visible(False)
        self.apply_button.set_sensitive(False)

    def choose(self):
        dialog = Gtk.FileDialog(title="CSV-Datei wählen")
        csv_filter = Gtk.FileFilter(name="CSV-Dateien")
        csv_filter.add_suffix("csv")
        filters = Gio.ListStore(item_type=Gtk.FileFilter)
        filters.append(csv_filter)
        dialog.set_filters(filters)

        def chosen(dialog, result):
            try:
                self.read(dialog.open_finish(result).get_path())
            except GLib.Error:
                pass
        dialog.open(self.page.window, None, chosen)

    def read(self, path):
        try:
            with open(path, "rb") as f:
                raw = f.read(4 * 1024 * 1024)
            try:
                self.text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                self.text = raw.decode("cp1252")   # a file saved by German Excel
        except OSError as error:
            self.show_error(str(error))
            return
        import os
        self.file_row.set_title(os.path.basename(path))
        self.page.ask({"command": "import_preview", "csv": self.text}, self.previewed)

    # --- beste.schule -------------------------------------------------------------------

    def beste_status(self, answer):
        if "error" in answer:
            return
        self.client_row.set_visible(not answer.get("from_config"))
        self.client_row.set_text(self.beste_test.get("client_id") or answer.get("client_id") or "")
        self.update_sign_in_button()
        if self.beste_test.get("uri_file"):
            self.sign_in()

    def update_sign_in_button(self):
        self.sign_in_button.set_sensitive(not self.client_row.get_visible()
                                          or bool(self.client_row.get_text().strip()))

    def sign_in(self):
        self.clear_preview()
        self.beste_row.set_subtitle("Anmeldung im Browser …")
        self.sign_in_button.set_visible(False)
        self.spinner.set_visible(True)
        request = {"command": "beste_start"}
        if self.client_row.get_visible():
            request["client_id"] = self.client_row.get_text().strip()
        self.page.ask(request, self.started)

    def started(self, answer):
        if "error" in answer:
            self.signed_out()
            self.show_error(answer["error"])
            return
        if self.beste_test.get("uri_file"):
            with open(self.beste_test["uri_file"], "w", encoding="utf-8") as f:
                f.write(answer["uri"] + "\n")
            if self.page.window.report_file:
                self.write_test_report({"waiting": True})
        else:
            Gtk.UriLauncher(uri=answer["uri"]).launch(self.page.window, None, None)
        self.polling = GLib.timeout_add(1000, self.poll)

    def poll(self):
        def done(answer):
            if self.polling is None:
                return
            if answer.get("state") == "loading":
                self.beste_row.set_subtitle("Daten werden geladen …")
            if answer.get("state") in ("waiting", "loading"):
                self.polling = GLib.timeout_add(1000, self.poll)
                return
            self.polling = None
            if "error" in answer:
                self.signed_out()
                self.show_error(answer["error"])
                self.write_test_report({"beste_error": answer["error"]})
                return
            counts = answer["counts"]
            self.beste_row.set_subtitle(GLib.markup_escape_text(" · ".join(p for p in (
                answer.get("school", ""), f"{counts['pupils']} Schüler:innen", f"{counts['teachers']} Lehrer:innen",
                f"{counts['classes']} Klassen", f"{counts['groups']} Gruppen") if p)))
            self.previewed(answer)
            self.signed_out()
            shown = {"beste": {"school": answer.get("school", ""), "counts": counts,
                               "new_groups": len(answer["preview"].get("new_groups", [])),
                               "refreshed": answer.get("refreshed", 0)}}
            self.write_test_report(shown)
            if self.beste_test:
                GLib.timeout_add(6000, self.scroll_to_end, shown)
        self.page.ask({"command": "beste_poll", "old_word": tr("old", "alt")}, done)
        return GLib.SOURCE_REMOVE

    def signed_out(self):
        self.spinner.set_visible(False)
        self.sign_in_button.set_visible(True)
        self.sign_in_button.set_label("Erneut anmelden …" if self.preview is not None else "Anmelden …")
        if self.preview is None:
            self.beste_row.set_subtitle("Nicht angemeldet")

    def stop_sign_in(self):
        if self.polling is not None:
            GLib.source_remove(self.polling)
            self.polling = None
            self.page.ask({"command": "beste_cancel"}, lambda _a: None)
        if hasattr(self, "spinner"):
            self.signed_out()

    def scroll_to_end(self, shown):
        """VM test: the end of the content, for a second screenshot; the
        report says how far the content scrolls."""
        adjustment = self.scroller.get_vadjustment()
        adjustment.set_value(adjustment.get_upper() - adjustment.get_page_size())
        self.write_test_report(dict(shown, scroll={"upper": adjustment.get_upper(), "page": adjustment.get_page_size(),
                                                   "value": adjustment.get_value()}))
        return GLib.SOURCE_REMOVE

    def write_test_report(self, data):
        """VM test (--beste-schule): what the dialog shows, as the page's report."""
        path = self.page.window.report_file
        if not self.beste_test or not path:
            return
        report = dict(self.page.write_report(), page="konten", **data)
        if self.preview is not None:
            report["import_preview"] = {k: len(self.preview[k]) for k, _t, _s in self.KINDS}
            report["preview_items"] = {k: [{"username": i["username"], "changes": i.get("changes", []),
                                            "groups": i.get("groups", [])} for i in self.preview[k]]
                                       for k, _t, _s in self.KINDS}
            report["groups"] = {"new": len(self.preview.get("new_groups", [])),
                                "folders": self.preview.get("folders", []),
                                "changed": self.preview.get("changed_groups", []),
                                "missing": [{"name": i["name"], "bytes": i.get("bytes"),
                                             "kept_name": i.get("kept_name", ""), "subtitle": r.get_subtitle(),
                                             "choice": ("keep", "delete")[r.get_selected()]}
                                            for i, r in self.old_rows]}
        report["client_id_shown"] = self.client_row.get_visible()
        import json
        with open(path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False)

    # --- The preview ----------------------------------------------------------------------

    def show_error(self, text):
        self.error.set_label(text)
        self.error.set_visible(True)
        self.apply_button.set_sensitive(False)

    def previewed(self, answer):
        if "error" in answer:
            self.file_row.set_subtitle("")
            self.show_error(answer["error"])
            return
        self.error.set_visible(False)
        self.preview = answer["preview"]
        if not self.beste():
            self.file_row.set_subtitle(f"{answer['rows']} Zeilen")
        changed_groups = self.preview.get("changed_groups", [])
        old_groups = self.preview.get("missing_groups", [])
        extra = {"changed": len(changed_groups), "missing": len(old_groups)}
        for key, _text, _style in self.KINDS:
            self.numbers[key].set_label(str(len(self.preview[key]) + extra.get(key, 0)))
        self.cards.set_visible(True)
        while self.list.get_first_child():
            self.list.remove(self.list.get_first_child())
        shown = 0
        # Groups first: a new one whose folder cannot have its name, and the changed ones.
        for style, text, items in (("success", "neu", self.preview.get("folders", [])),
                                   ("warning", "geändert", changed_groups)):
            for item in items[:200]:
                row = Adw.ActionRow(title=GLib.markup_escape_text(item["name"]),
                                    subtitle=KIND_NAMES.get(item.get("kind"), "Gruppe"))
                tag = badge(text)
                tag.add_css_class(style)
                tag.set_valign(Gtk.Align.CENTER)
                row.add_suffix(tag)
                detail = "; ".join(item["changes"]) if "changes" in item else f"Ordner {item['dir']}"
                row.add_suffix(Gtk.Label(label=detail, css_classes=["dim-label"], ellipsize=Pango.EllipsizeMode.END,
                                         max_width_chars=34))
                self.list.append(row)
                shown += 1
        for key, text, style in self.KINDS:
            for item in self.preview[key][:200]:
                row = Adw.ActionRow(title=GLib.markup_escape_text(item["display_name"]),
                                    subtitle=item["username"])
                tag = badge(text)
                tag.add_css_class(style)
                tag.set_valign(Gtk.Align.CENTER)
                row.add_suffix(tag)
                detail = "; ".join(item.get("changes", [])) if key == "changed" else \
                    " · ".join([ROLE_NAMES.get(item["role"], "")] + item.get("groups", [])[:2])
                row.add_suffix(Gtk.Label(label=detail, css_classes=["dim-label"], ellipsize=Pango.EllipsizeMode.END,
                                         max_width_chars=34))
                self.list.append(row)
                shown += 1
        self.list.set_visible(shown > 0)
        self.missing_group.set_visible(bool(self.preview["missing"]))
        self.show_old_groups(old_groups)
        self.apply_button.set_sensitive(bool(self.preview["new"] or self.preview["changed"]
                                             or self.preview["missing"] or self.preview.get("new_groups")
                                             or changed_groups or old_groups))
        self.page.report["import_preview"] = {k: len(self.preview[k]) for k, _t, _s in self.KINDS}

    def show_old_groups(self, groups):
        for row in getattr(self, "old_widgets", []):
            self.old_groups.remove(row)
        self.old_widgets, self.old_rows = [], []
        self.old_groups.set_visible(bool(groups))
        if not groups:
            return
        # Every one of them has an id of the source that the source no longer has (a group made
        # by hand or by a CSV file is never here): löschen is proposed.
        choices = ["behalten", "löschen"]

        def subtitle(item, row):
            parts = [KIND_NAMES.get(item["kind"], "Gruppe")]
            if item.get("bytes") is not None:
                parts.append(size_text(item["bytes"]))
            if row.get_selected() == 0 and item.get("replaced"):
                parts.append(f"heißt dann {item['kept_name']}")
            row.set_subtitle(GLib.markup_escape_text(" · ".join(parts)))
        if len(groups) > 1:
            everything = Adw.ComboRow(title="Alle", model=Gtk.StringList.new(choices), selected=1)
            everything.connect("notify::selected", lambda row, _p: [r.set_selected(row.get_selected())
                                                                    for _i, r in self.old_rows])
            self.old_groups.add(everything)
            self.old_widgets.append(everything)
        for item in sorted(groups, key=lambda g: (-(g.get("bytes") or 0), g["name"].lower())):
            row = Adw.ComboRow(title=GLib.markup_escape_text(item["name"]), model=Gtk.StringList.new(choices))
            row.connect("notify::selected", lambda r, _p, item=item: subtitle(item, r))
            row.set_selected(1)
            subtitle(item, row)
            self.old_groups.add(row)
            self.old_widgets.append(row)
            self.old_rows.append((item, row))

    def apply(self):
        missing = ("keep", "lock", "delete")[self.missing.get_selected()] if self.missing_group.get_visible() else "keep"
        delete_groups = [item["id"] for item, row in self.old_rows if row.get_selected() == 1]

        def done(answer):
            if "error" in answer:
                self.show_error(answer["error"])
                return
            result = answer["result"]
            self.close()
            self.page.toast(f"{len(result['new'])} neu, {len(result['changed'])} geändert"
                            + (f", {len(result['locked'])} gesperrt" if result.get("locked") else "")
                            + (f", {len(result['deleted'])} gelöscht" if result["deleted"] else "")
                            + (f", {len(result['deleted_groups'])} Gruppen gelöscht"
                               if result.get("deleted_groups") else ""))
            self.page.refresh()
        self.apply_button.set_sensitive(False)
        if self.beste():
            self.page.ask({"command": "beste_apply", "missing": missing, "delete_groups": delete_groups}, done)
        else:
            self.page.ask({"command": "import_apply", "csv": self.text, "missing": missing}, done)


# --- Gruppen --------------------------------------------------------------------------------

class GroupsPage(Page):
    title = "Gruppen"

    def __init__(self, window):
        super().__init__(window)
        self.groups, self.selected = [], None
        create = Gtk.Button(child=Adw.ButtonContent(icon_name="list-add-symbolic", label="Gruppe anlegen"))
        create.connect("clicked", lambda _b: self.create())
        self.header.pack_start(create)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, valign=Gtk.Align.START)
        self.list.add_css_class("boxed-list")
        self.list.connect("row-selected", lambda _l, row: self.show(row))
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_top=12, margin_bottom=12,
                        margin_start=12, margin_end=12)
        inner.append(self.list)
        self.empty = Adw.StatusPage(icon_name="system-users-symbolic", title="Noch keine Gruppen", visible=False)
        inner.append(self.empty)
        left = Gtk.ScrolledWindow(hexpand=True, child=inner)
        self.details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=360, visible=False)
        self.details.add_css_class("view")
        row = Gtk.Box(vexpand=True)
        row.append(left)
        row.append(self.details)
        self.body.append(row)

    @staticmethod
    def subtitle(group):
        parts = []
        if group["pupils"]:
            parts.append(f"{group['pupils']} Schüler:in" if group["pupils"] == 1 else f"{group['pupils']} Schüler:innen")
        teachers = len(group["teachers"])
        if teachers:
            parts.append(f"{teachers} Lehrer:in" if teachers == 1 else f"{teachers} Lehrer:innen")
        if not parts:
            parts.append("keine Mitglieder")
        parts.append("aus dem Import" if group["source"] not in ("", "manual") else "hier angelegt")
        if group.get("dir") and group["dir"] != group["name"]:
            parts.append(f"Ordner {GLib.markup_escape_text(group['dir'])}")
        return " · ".join(parts)

    def refresh(self):
        def loaded(answer):
            if "error" in answer:
                error_toast(self, answer)
                return
            self.status(answer)
            self.groups = sorted(answer["groups"], key=lambda g: (g["kind"] != "class", g["name"].lower()))
            while self.list.get_first_child():
                self.list.remove(self.list.get_first_child())
            for group in self.groups:
                row = Adw.ActionRow(title=GLib.markup_escape_text(group["name"]), subtitle=self.subtitle(group))
                row.group = group
                self.list.append(row)
                if group["id"] == self.selected:
                    self.list.select_row(row)
            self.list.set_visible(bool(self.groups))
            self.empty.set_visible(not self.groups)
            if not any(g["id"] == self.selected for g in self.groups):
                self.show(None)
            self.window.page_loaded(self)
        self.ask({"command": "accounts"}, loaded)

    def show(self, row):
        while self.details.get_first_child():
            self.details.remove(self.details.get_first_child())
        group = row.group if row else None
        self.selected = group["id"] if group else None
        self.details.set_visible(group is not None)
        if group is None:
            return
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18, margin_bottom=18,
                      margin_start=18, margin_end=18)
        title = Gtk.Label(label=group["name"], xalign=0)
        title.add_css_class("title-3")
        box.append(title)
        prefs = Adw.PreferencesGroup()
        members = Adw.ActionRow(title="Mitglieder")
        members.add_suffix(Gtk.Label(label=str(group["members"]), css_classes=["dim-label"]))
        prefs.add(members)
        teachers = group["teachers"]
        prefs.add(Adw.ActionRow(title="Lehrer:innen", subtitle=GLib.markup_escape_text(
            ", ".join(teachers[:3]) + (f", +{len(teachers) - 3}" if len(teachers) > 3 else "") or "–")))
        folder = Adw.SwitchRow(title="Gruppenordner", active=group["folder"])
        folder.connect("notify::active", lambda r, _p: self.update(group, folder=r.get_active()))
        prefs.add(folder)
        box.append(prefs)
        delete = Gtk.Button(label="Gruppe löschen")
        delete.add_css_class("destructive-action")
        delete.connect("clicked", lambda _b: self.delete(group))
        box.append(delete)
        self.details.append(box)

    def update(self, group, **changes):
        if all(group.get(k) == v for k, v in changes.items()):
            return
        self.ask({"command": "update_group", "id": group["id"], **changes},
                 lambda a: error_toast(self, a) if "error" in a else self.refresh())

    def delete(self, group):
        dialog = Adw.AlertDialog(heading=f"Gruppe {group['name']} löschen?",
                                 body="Die Dateien im Gruppenordner bleiben auf dem Server.")
        dialog.add_response("cancel", "Abbrechen")
        dialog.add_response("delete", "Löschen")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, r: r == "delete" and self.ask(
            {"command": "delete_group", "id": group["id"]},
            lambda a: error_toast(self, a) if "error" in a else self.refresh()))
        dialog.present(self.window)

    def create(self):
        dialog = Adw.AlertDialog(heading="Gruppe anlegen")
        entry = Gtk.Entry(placeholder_text="Name", activates_default=True)
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", "Abbrechen")
        dialog.add_response("create", "Anlegen")
        dialog.set_response_appearance("create", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("create")

        def response(_d, answer):
            if answer == "create":
                def done(a):
                    if "error" in a:
                        error_toast(self, a)
                        return
                    self.selected = a["group"]["id"]
                    self.refresh()
                self.ask({"command": "create_group", "name": entry.get_text()}, done)
        dialog.connect("response", response)
        dialog.present(self.window)

    def write_report(self):
        return {"rows": [{"name": g["name"], "subtitle": self.subtitle(g), "folder": g["folder"]} for g in self.groups],
                "banner": self.banner.get_revealed()}


# --- Ordner ----------------------------------------------------------------------------------

class FoldersPage(Page):
    title = "Ordner"

    def __init__(self, window):
        super().__init__(window)
        self.accounts, self.groups, self.usage, self.rows = [], [], {}, []
        fix = Gtk.Button(child=Adw.ButtonContent(icon_name="view-refresh-symbolic", label="Mit Ordnern abgleichen"))
        fix.connect("clicked", lambda _b: self.fix())
        self.header.pack_end(fix)
        self.page = Adw.PreferencesPage()
        self.body.append(self.page)
        self.groups_box = None

    def refresh(self):
        def loaded(answer):
            if "error" in answer:
                error_toast(self, answer)
                return
            self.status(answer)
            self.accounts, self.groups = answer["accounts"], answer["groups"]
            self.school_write = answer.get("school_write", "teachers")
            self.ask({"command": "usage"}, usage)

        def usage(answer):
            self.usage = {i["id"]: i["bytes"] for i in answer.get("items", [])}
            self.build()
            self.window.page_loaded(self)
        self.ask({"command": "accounts"}, loaded)

    def write_row(self, title, subtitle, current, changed):
        row = Adw.ComboRow(title=GLib.markup_escape_text(title), subtitle=subtitle,
                           model=Gtk.StringList.new(list(WRITE_NAMES.values())))
        row.set_selected(list(WRITE_NAMES).index(current))
        row.connect("notify::selected", lambda r, _p: changed(list(WRITE_NAMES)[r.get_selected()]))
        self.rows.append({"title": title, "subtitle": subtitle, "write": WRITE_NAMES[current]})
        return row

    def build(self):
        self.body.remove(self.page)
        self.page = Adw.PreferencesPage()
        self.body.append(self.page)
        self.rows = []
        own = Adw.PreferencesGroup(title="Eigene Ordner")
        row = Adw.ActionRow(title="Persönlicher Ordner")
        row.add_suffix(Gtk.Label(label=f"{len(self.accounts)} Ordner", css_classes=["dim-label"]))
        own.add(row)
        self.page.add(own)
        groups = Adw.PreferencesGroup(title="Gruppen")
        groups.set_header_suffix(Gtk.Label(label="Schreibrecht", css_classes=["dim-label"],
                                           valign=Gtk.Align.END))
        with_folder = [g for g in sorted(self.groups, key=lambda g: (g["kind"] != "class", g["name"].lower()))
                       if g["folder"]]
        for group in with_folder:
            groups.add(self.write_row(group["name"], f"{size_text(self.usage.get(group['id'], 0))} belegt",
                                      group["write"], lambda value, g=group: self.update_group(g, value)))
        if not with_folder:
            groups.add(Adw.ActionRow(title="Keine Gruppenordner"))
        self.page.add(groups)
        school = Adw.PreferencesGroup(title="Schule")
        school.add(self.write_row("Schule", f"{size_text(self.usage.get('schule', 0))} belegt", self.school_write,
                                  self.update_school))
        self.page.add(school)
        person = Adw.PreferencesGroup(title="Ordner einer Person")
        search = Adw.EntryRow(title="Schüler:in suchen")
        person.add(search)
        self.found = []

        def found_changed(_row):
            for old in self.found:
                person.remove(old)
            self.found = []
            text = search.get_text().strip().lower()
            if len(text) < 2:
                return
            for account in [a for a in self.accounts if a["role"] == "pupil"
                            and (text in a["display_name"].lower() or text in a["username"])][:5]:
                row = Adw.ActionRow(title=GLib.markup_escape_text(account["display_name"]),
                                    subtitle=" · ".join([account["username"]] + account["groups"][:1]))
                button = Gtk.Button(child=Adw.ButtonContent(icon_name="folder-open-symbolic",
                                                            label="Ordner öffnen"),
                                    valign=Gtk.Align.CENTER)
                button.add_css_class("flat")
                button.connect("clicked", lambda _b, a=account: self.open_folder(a))
                row.add_suffix(button)
                person.add(row)
                self.found.append(row)
        search.connect("changed", found_changed)
        self.page.add(person)

    def update_group(self, group, value):
        if group["write"] != value:
            self.ask({"command": "update_group", "id": group["id"], "write": value},
                     lambda a: error_toast(self, a) if "error" in a else self.refresh())

    def update_school(self, value):
        if self.school_write != value:
            self.ask({"command": "set_school_write", "write": value},
                     lambda a: error_toast(self, a) if "error" in a else self.refresh())

    def open_folder(self, account):
        def done(answer):
            if "error" in answer:
                error_toast(self, answer)
                return
            # GNOME's admin:// location (gvfs), with the main password.
            try:
                Gio.AppInfo.launch_default_for_uri("admin://" + answer["path"], None)
            except GLib.Error:
                files = Gio.DesktopAppInfo.new("org.gnome.Nautilus.desktop")
                if files:
                    files.launch_uris(["admin://" + answer["path"]], None)
        self.ask({"command": "open_folder", "id": account["id"]}, done)

    def fix(self):
        self.toast("Ordner werden abgeglichen …")

        def done(answer):
            if "error" in answer:
                error_toast(self, answer)
                return
            self.toast("Ordner abgeglichen.")
            self.refresh()
        self.ask({"command": "fix_folders"}, done)

    def write_report(self):
        return {"rows": self.rows, "banner": self.banner.get_revealed()}


# --- Tablets --------------------------------------------------------------------------------

class FreeAppsDialog(Adw.Dialog):
    """Finds a free app by its name or by what it does (goldfish_free_apps)."""

    loaded = None           # one list for as long as the app is open

    def __init__(self, page):
        super().__init__(title="Freie Apps suchen", content_width=520, content_height=560)
        self.page = page
        self.search = Gtk.SearchEntry(placeholder_text="Zum Beispiel Zeichnen oder Vokabeln", margin_start=12, margin_end=12, margin_bottom=6)
        self.search.connect("search-changed", lambda _entry: self.show_found())
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START, margin_start=12, margin_end=12, margin_bottom=12)
        self.list.add_css_class("boxed-list")
        self.status = Adw.StatusPage(icon_name="system-search-symbolic")
        self.status.add_css_class("compact")
        self.stack = Gtk.Stack(vexpand=True)
        self.stack.add_named(self.status, "status")
        self.stack.add_named(Gtk.ScrolledWindow(child=self.list, hscrollbar_policy=Gtk.PolicyType.NEVER), "list")
        view = Adw.ToolbarView(content=self.stack)
        view.add_top_bar(Adw.HeaderBar())
        view.add_top_bar(self.search)
        self.set_child(view)
        self.set_focus(self.search)
        self.failed = False
        if FreeAppsDialog.loaded is None:
            background(self.load, self.done)
        self.show_found()

    @staticmethod
    def load():
        try:
            return {"list": free_apps.load()}
        except Exception as error:  # whatever is wrong with the network or the file
            return {"error": type(error).__name__}

    def done(self, answer):
        FreeAppsDialog.loaded, self.failed = answer.get("list"), "error" in answer
        self.show_found()

    def show_found(self):
        text, found = self.search.get_text(), []
        if self.failed:
            title, more = "Die Liste lässt sich gerade nicht laden", "Der Schulserver braucht dafür Internet."
        elif FreeAppsDialog.loaded is None:
            title, more = "Die Liste wird geladen …", ""
        elif len(text.strip()) < 2:
            title, more = "Wie heißt die App oder was soll sie können?", ""
        else:
            title, more = "Nichts gefunden", "Oft hilft ein englisches Wort."
            found = FreeAppsDialog.loaded.search(text)
        self.status.set_title(title)
        self.status.set_description(more or None)
        self.list.remove_all()
        for app in found:
            row = Adw.ActionRow(title=GLib.markup_escape_text(app["name"]), subtitle_lines=4,
                                subtitle=GLib.markup_escape_text("\n".join(filter(None, [app["text"], " ".join(app["notes"])]))))
            if app["package"] in self.page.data.get("chosen", []):
                row.add_suffix(badge("Schon dabei", grey=True))
            else:
                button = Gtk.Button(label="Aufnehmen", valign=Gtk.Align.CENTER, tooltip_text=f"{app['name']} aufnehmen")
                button.connect("clicked", lambda _b, app=app: self.choose(app))
                row.add_suffix(button)
            self.list.append(row)
        self.stack.set_visible_child_name("list" if found else "status")

    def choose(self, app):
        self.close()
        self.page.add_free(app)


class TabletsPage(Page):
    """android.json of the school, and the school's own apps
    (goldfish_android.Admin in the root helper)."""

    title = "Tablets"
    PIECE = 3 * 2 ** 20
    EXTRA = {"music-studio": ("Honeydew", "Eigene Musik machen. Jedes Tablet lädt 800 MB.")}

    def __init__(self, window):
        super().__init__(window)
        self.off = Adw.Banner(title="Die Einstellungen werden nicht verteilt. Einschalten: Geräte-Einrichtung, "
                                    "Seite Server.")
        self.body.append(self.off)
        self.page = Adw.PreferencesPage()
        self.body.append(self.page)
        self.data = {"file": None, "apps": [], "missing": []}

    def refresh(self):
        def loaded(answer):
            if "error" in answer:
                error_toast(self, answer)
                return
            self.data = answer
            self.build()
            self.window.page_loaded(self)
        self.ask({"command": "tablets_status"}, loaded)

    @staticmethod
    def button(icon, text, clicked, flat=True):
        button = Gtk.Button(valign=Gtk.Align.CENTER)
        if flat:
            button.set_icon_name(icon)
            button.set_tooltip_text(text)
            button.add_css_class("flat")
        else:
            button.set_child(Adw.ButtonContent(icon_name=icon, label=text))
        button.connect("clicked", lambda _b: clicked())
        return button

    def build(self):
        self.body.remove(self.page)
        self.page = Adw.PreferencesPage(vexpand=True)
        self.body.append(self.page)
        self.off.set_revealed(not self.data.get("distribute"))
        files = Adw.PreferencesGroup(title="Apps und Kiosk", description="Gilt für alle Tablets der Schule.")
        files.set_header_suffix(self.button("document-open-symbolic", "Datei wählen", self.choose_file, flat=False))
        item = self.data["file"]
        if item is None:
            files.add(Adw.ActionRow(title="Noch keine Datei", subtitle="Die Tablets behalten die Apps ihrer Einrichtung."))
        else:
            count = len(self.data["chosen"])
            text = "1 App" if count == 1 else f"{count} Apps"
            if item["kiosk"]:
                text += " · Kiosk: " + ", ".join(item["kiosk"])
            if item["unsigned"]:
                text += "\nOhne „signer“, die erste Installation braucht Internet: " + ", ".join(item["unsigned"])
            row = Adw.ActionRow(title="android.json", subtitle=GLib.markup_escape_text(text), subtitle_lines=4)
            row.add_suffix(self.button("document-save-symbolic", "Speichern unter …", self.export))
            row.add_suffix(self.button("user-trash-symbolic", "Entfernen", self.remove_file))
            files.add(row)
        self.page.add(files)
        free = Adw.PreferencesGroup(title="Freie Apps", description="Kostenlos und ohne Konto, von F-Droid. Die Standard-Apps bekommen "
                                    "die Tablets von selbst.")
        free.set_header_suffix(self.button("system-search-symbolic", "App suchen", self.search_apps, flat=False))
        for package in item["free"] if item else []:
            row = Adw.ActionRow(title=GLib.markup_escape_text(package))
            row.add_suffix(self.button("user-trash-symbolic", "Entfernen", lambda p=package: self.remove_free(p)))
            free.add(row)
        self.page.add(free)
        if self.data.get("extra"):
            extra = Adw.PreferencesGroup(title="Zusätzliche Apps", description="Kostenlos und ohne Konto. Die Tablets bekommen sie "
                                         "nur, wenn sie hier eingeschaltet sind.")
            for name, on in self.data["extra"].items():
                title, text = self.EXTRA.get(name, (name, ""))
                row = Adw.SwitchRow(title=title, subtitle=text, active=on)
                row.connect("notify::active", lambda row, _p, name=name: self.set_extra(name, row.get_title(), row.get_active()))
                extra.add(row)
            self.page.add(extra)
        apps = Adw.PreferencesGroup(title="Eigene Apps", description="Apps, die es weder bei F-Droid noch unter einer "
                                    "festen Adresse gibt, als APK, APKS, XAPK oder APKM. Die Schule braucht die Erlaubnis des Herausgebers, "
                                    "sie zu verteilen.")
        apps.set_header_suffix(self.button("list-add-symbolic", "App hinzufügen", self.choose_apk, flat=False))
        for app in self.data["apps"]:
            texts = [f"Version {app['version_name'] or app['version_code']}", size_text(app["size"])]
            if not app["listed"]:
                texts.append("steht nicht in der Liste, wird nicht verteilt")
            row = Adw.ActionRow(title=GLib.markup_escape_text(app["package"]),
                                subtitle=GLib.markup_escape_text(" · ".join(texts)))
            row.add_suffix(self.button("user-trash-symbolic", "Entfernen", lambda p=app["package"]: self.remove_app(p)))
            apps.add(row)
        for package in self.data["missing"]:
            row = Adw.ActionRow(title=GLib.markup_escape_text(package), subtitle="steht in der Liste, die Datei fehlt noch")
            row.add_css_class("goldfish-old")
            apps.add(row)
        if not self.data["apps"] and not self.data["missing"]:
            apps.add(Adw.ActionRow(title="Keine eigenen Apps"))
        self.page.add(apps)

    def confirm(self, heading, body, work, label="Entfernen"):
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("cancel", "Abbrechen")
        dialog.add_response("ok", label)
        dialog.set_response_appearance("ok", Adw.ResponseAppearance.DESTRUCTIVE if label == "Entfernen" else
                                       Adw.ResponseAppearance.SUGGESTED)
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, answer: answer == "ok" and work())
        dialog.present(self.window)

    def finished(self, text):
        def done(answer):
            if "error" in answer:
                self.failure(answer["error"])
                return
            self.toast(text)
            self.refresh()
        return done

    def failure(self, text):
        """Longer than a toast: the lines of a file with their problems."""
        dialog = Adw.AlertDialog(heading="Nicht übernommen", body=text)
        dialog.add_response("ok", "OK")
        dialog.present(self.window)

    def pick(self, title, name, patterns, chosen):
        kind = Gtk.FileFilter(name=name)
        for pattern in patterns:
            kind.add_pattern(pattern)
        dialog = Gtk.FileDialog(title=title, default_filter=kind)

        def done(dialog, result):
            try:
                path = dialog.open_finish(result).get_path()
            except GLib.Error:
                return
            if path:
                chosen(path)
        dialog.open(self.window, None, done)

    def choose_file(self):
        self.pick("android.json wählen", "android.json", ("*.json",), self.take_file)

    def take_file(self, path):
        try:
            with open(path, encoding="utf-8-sig") as f:
                text = f.read(1024 * 1024)
        except (OSError, UnicodeDecodeError):
            self.failure("Die Datei lässt sich nicht lesen.")
            return
        self.ask({"command": "tablets_put", "text": text},
                 self.finished("Übernommen. Die Tablets holen es beim nächsten Start."))

    def export(self):
        def loaded(answer):
            if "error" in answer:
                self.failure(answer["error"])
                return
            dialog = Gtk.FileDialog(title="Speichern unter", initial_name="android.json")

            def done(dialog, result):
                try:
                    path = dialog.save_finish(result).get_path()
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(answer["text"])
                except GLib.Error:
                    return
                except (OSError, TypeError):
                    self.failure("Die Datei lässt sich nicht speichern.")
            dialog.save(self.window, None, done)
        self.ask({"command": "tablets_get"}, loaded)

    def remove_file(self):
        self.confirm("android.json entfernen?", "Die Tablets behalten, was sie zuletzt bekommen haben.",
                     lambda: self.ask({"command": "tablets_put", "text": None}, self.finished("Entfernt.")))

    def choose_apk(self):
        # An app in several parts comes as one file, whatever its name ends with.
        self.pick("App wählen", "Android-Apps", ("*.apk", "*.apks", "*.xapk", "*.apkm"), self.take_apk)

    def take_apk(self, path):
        checking = Adw.Toast(title="Die App wird geprüft …", timeout=0)
        self.window.toasts.add_toast(checking)

        def work():
            answer, first = {"error": "Die Datei ist leer."}, True
            with open(path, "rb") as f:
                piece = f.read(self.PIECE)
                while piece:
                    following = f.read(self.PIECE)
                    answer = self.window.ask({"command": "tablets_upload", "data": base64.b64encode(piece).decode(),
                                              "first": first, "last": not following})
                    if "error" in answer:
                        break
                    piece, first = following, False
            return answer

        def done(answer):
            checking.dismiss()
            if answer.get("unlisted"):
                app = answer["app"]
                self.confirm("In die Liste aufnehmen?",
                             f"{app['package']}, Version {app['version_name'] or app['version_code']}\n\n"
                             f"Signatur (SHA-256):\n{app['signers'][0]}",
                             lambda: self.ask({"command": "tablets_add"}, self.finished("Aufgenommen.")), "Aufnehmen")
            else:
                self.finished("Neue Version übernommen.")(answer)
        background(work, done)

    def search_apps(self):
        FreeAppsDialog(self).present(self.window)

    def add_free(self, app):
        """Without a file so far, the tablets still have the list of their setup: this one takes its place."""
        self.begin_list(app["name"], lambda: self.ask(
            {"command": "tablets_add_free", "package": app["package"], "signer": app["signer"]},
            self.finished(f"{app['name']} ist aufgenommen.")))

    def begin_list(self, name, add):
        """ADD(), after a question if it begins the list of the school."""
        if self.data["file"] is None:
            self.confirm("Die Liste der Schule beginnen?", f"Alle Tablets bekommen dann die Standard-Apps und {name}. "
                         "Andere Apps aus ihrer Einrichtung entfernen sie beim nächsten Zurücksetzen.", add, "Beginnen")
        else:
            add()

    def set_extra(self, name, title, on):
        GLib.idle_add(self.build)       # the switch shows what is kept, whatever the answer will be
        text = f"{title} ist aufgenommen." if on else f"Entfernt. Die Tablets entfernen {title} beim nächsten Zurücksetzen."
        self.begin_list(title, lambda: self.ask({"command": "tablets_extra", "name": name, "on": on}, self.finished(text)))

    def remove_free(self, package):
        self.confirm(f"{package} entfernen?", "Die Tablets entfernen die App beim nächsten Zurücksetzen.",
                     lambda: self.ask({"command": "tablets_drop_free", "package": package}, self.finished("Entfernt.")))

    def remove_app(self, package):
        self.confirm(f"{package} entfernen?", "Die Datei wird vom Schulserver gelöscht. Auf den Tablets bleibt die App, "
                     "bis sie auch aus der Liste entfernt ist.",
                     lambda: self.ask({"command": "tablets_drop", "package": package}, self.finished("Entfernt.")))

    def write_report(self):
        return self.data


# --- Speicher -----------------------------------------------------------------------------

class StoragePage(Page):
    title = "Speicher"

    def __init__(self, window):
        super().__init__(window)
        self.items, self.data = [], {}
        reload_button = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Aktualisieren")
        reload_button.connect("clicked", lambda _b: self.refresh(rescan=True))
        self.header.pack_end(reload_button)
        clamp = Adw.Clamp(maximum_size=760, margin_top=18, margin_bottom=18, margin_start=12, margin_end=12)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        clamp.set_child(box)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=12, margin_bottom=12,
                       margin_start=14, margin_end=14)
        top = Gtk.Box(spacing=12)
        self.used = Gtk.Label(xalign=0, hexpand=True)
        self.free = Gtk.Label(xalign=1)
        self.free.add_css_class("heading")
        top.append(self.used)
        top.append(self.free)
        self.bar = Gtk.LevelBar(min_value=0, max_value=1)
        self.bar.remove_offset_value(Gtk.LEVEL_BAR_OFFSET_LOW)
        self.bar.remove_offset_value(Gtk.LEVEL_BAR_OFFSET_HIGH)
        self.bar.remove_offset_value(Gtk.LEVEL_BAR_OFFSET_FULL)
        card.append(top)
        card.append(self.bar)
        frame = Gtk.Frame(child=card)
        frame.add_css_class("card")
        box.append(frame)
        head = Gtk.Box(spacing=12)
        title = Gtk.Label(label="Belegung", xalign=0, hexpand=True)
        title.add_css_class("heading")
        self.kind = Adw.ToggleGroup()
        for name, label in (("all", "Alle"), ("account", "Konten"), ("group", "Gruppenordner")):
            self.kind.add(Adw.Toggle(name=name, label=label))
        self.kind.set_active_name("all")
        self.kind.connect("notify::active", lambda *_: self.fill())
        head.append(title)
        head.append(self.kind)
        box.append(head)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.add_css_class("boxed-list")
        box.append(self.list)
        self.body.append(Gtk.ScrolledWindow(child=clamp, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))

    def refresh(self, rescan=False):
        def loaded(answer):
            if "error" in answer:
                error_toast(self, answer)
                return
            self.status(answer)
            self.data, self.items = answer, answer.get("items", [])
            total, free = answer.get("total", 0), answer.get("free", 0)
            self.used.set_label(f"Belegt {size_text(total - free)} von {size_text(total)}")
            self.free.set_label(f"{size_text(free)} frei")
            self.bar.set_value((total - free) / total if total else 0)
            if answer.get("read_only"):
                self.free.add_css_class("error")
            else:
                self.free.remove_css_class("error")
            self.fill()
            self.window.page_loaded(self)
        self.ask({"command": "usage", "rescan": rescan}, loaded)

    def subtitle(self, item):
        if item["kind"] == "account":
            parts = [ROLE_NAMES.get(item.get("role"), "")] + ([item["class"]] if item.get("class") else [])
        elif item["kind"] == "group":
            parts = ["Gruppenordner"]
        else:
            parts = ["Schulordner"]
        if item.get("largest") and item.get("largest_bytes", 0) >= 100e6:
            by = f", von {item['largest_by']}" if item.get("largest_by") and item["kind"] != "account" else ""
            parts.append(f"größte Datei: {item['largest']}, {size_text(item['largest_bytes'])}{by}")
        return " · ".join(p for p in parts if p)

    def shown(self):
        kind = self.kind.get_active_name()
        return [i for i in self.items if kind == "all" or i["kind"] == kind]

    def fill(self):
        while self.list.get_first_child():
            self.list.remove(self.list.get_first_child())
        items = self.shown()[:100]
        largest = max([i["bytes"] for i in items] + [1])
        icons = {"account": "avatar-default-symbolic", "group": "system-users-symbolic", "school": "folder-symbolic"}
        for item in items:
            row = Adw.ActionRow(title=GLib.markup_escape_text(item["name"]),
                                subtitle=GLib.markup_escape_text(self.subtitle(item)))
            row.add_prefix(Gtk.Image(icon_name=icons[item["kind"]]))
            bar = Gtk.LevelBar(min_value=0, max_value=1, value=item["bytes"] / largest, width_request=120,
                               valign=Gtk.Align.CENTER)
            bar.remove_offset_value(Gtk.LEVEL_BAR_OFFSET_LOW)
            bar.remove_offset_value(Gtk.LEVEL_BAR_OFFSET_HIGH)
            bar.remove_offset_value(Gtk.LEVEL_BAR_OFFSET_FULL)
            row.add_suffix(bar)
            size = Gtk.Label(label=size_text(item["bytes"]), width_chars=8, xalign=1)
            size.add_css_class("heading")
            row.add_suffix(size)
            self.list.append(row)
        if not items:
            self.list.append(Adw.ActionRow(title="Noch keine Ordner"))

    def write_report(self):
        return {"rows": [{"name": i["name"], "kind": i["kind"], "bytes": i["bytes"], "subtitle": self.subtitle(i)}
                         for i in self.shown()],
                "banner": self.banner.get_revealed(), "free": self.data.get("free"),
                "read_only": self.data.get("read_only")}


# --- New passwords for Schüler:innen: teacher mode, and the admin password ------------------

def pupil_view(model, reset):
    """The list of Schüler:innen, each with "Passwort neu setzen" (RESET)."""
    def setup(_factory, item, key):
        if key == "action":
            button = Gtk.Button(label="Passwort neu setzen")
            button.connect("clicked", lambda b: reset(b.pupil))
            item.set_child(button)
        else:
            item.set_child(Gtk.Box(spacing=6))

    def bind(_factory, item, key):
        pupil = item.get_item().data
        widget = item.get_child()
        if key == "action":
            widget.pupil = pupil
            return
        while widget.get_first_child():
            widget.remove(widget.get_first_child())
        if key == "groups":
            for name in pupil["groups"]:
                widget.append(badge(name, grey=True))
        else:
            widget.append(Gtk.Label(label=pupil[key], xalign=0))
    view = Gtk.ColumnView(model=Gtk.NoSelection(model=model), show_row_separators=True, vexpand=True)
    view.add_css_class("data-table")
    for key, title, expand in (("display_name", "Name", True), ("username", "Benutzername", True),
                               ("groups", "Gruppen", True), ("action", "", False)):
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", setup, key)
        factory.connect("bind", bind, key)
        view.append_column(Gtk.ColumnViewColumn(title=title, factory=factory, expand=expand))
    return view


def pupil_matches(pupil, text):
    text = text.strip().lower()
    return not text or any(text in s.lower() for s in [pupil["display_name"], pupil["username"]] + pupil["groups"])


class PupilsPage(Page):
    """What the admin password opens of the accounts: the list of
    Schüler:innen and "Passwort neu setzen" (the root helper refuses more)."""

    title = "Schüler:innen"

    def __init__(self, window):
        super().__init__(window)
        self.search = Gtk.SearchEntry(hexpand=True, placeholder_text="Name, Benutzername, Gruppe …",
                                      margin_top=8, margin_bottom=8, margin_start=12, margin_end=12)
        self.search.connect("search-changed", lambda _e: self.filter.changed(Gtk.FilterChange.DIFFERENT))
        self.store = Gio.ListStore(item_type=Item)
        self.filter = Gtk.CustomFilter.new(lambda item: pupil_matches(item.data, self.search.get_text()))
        self.body.append(self.search)
        self.body.append(Gtk.ScrolledWindow(child=pupil_view(Gtk.FilterListModel(model=self.store, filter=self.filter),
                                                            self.reset), vexpand=True))

    def refresh(self):
        def loaded(answer):
            if "error" in answer:
                error_toast(self, answer)
                return
            self.store.remove_all()
            for pupil in sorted(answer["pupils"], key=lambda p: p["display_name"].lower()):
                self.store.append(Item(pupil))
            self.report["pupils"] = answer["pupils"]
            self.window.page_loaded(self)
        self.ask({"command": "pupils"}, loaded)

    def reset(self, pupil):
        def done(answer):
            if "error" in answer:
                error_toast(self, answer)
                return
            password_dialog(self.window, answer["display_name"], answer["password"])
            self.report["reset"] = {"username": pupil["username"], "password": answer["password"]}
        self.ask({"command": "reset_pupil", "id": pupil["id"]}, done)

    def write_report(self):
        return self.report


# --- Teacher mode ---------------------------------------------------------------------------

class TeacherWindow(Adw.ApplicationWindow):
    """The app in teacher mode: the accounts with the role Schüler:in and
    "Passwort neu setzen"; nothing else (the server enforces it)."""

    def __init__(self, app, ask, report=None, reset=None):
        super().__init__(application=app, title="Schulserver", default_width=900, default_height=640)
        self.ask_helper, self.report_file, self.reset_name = ask, report, reset
        self.pupils, self.last_reset, self.own_groups = [], {}, []
        self.toasts = Adw.ToastOverlay()
        header = Adw.HeaderBar(title_widget=Adw.WindowTitle(title="Schüler:innen"))
        self.search = Gtk.SearchEntry(hexpand=True, placeholder_text="Name, Benutzername, Gruppe …",
                                      margin_top=8, margin_bottom=8, margin_start=12, margin_end=12)
        self.search.connect("search-changed", lambda _e: self.filter.changed(Gtk.FilterChange.DIFFERENT))
        # Meine Gruppen (the teacher's own groups) or all Schüler:innen.
        self.scope = Gtk.DropDown(model=Gtk.StringList.new(["Meine Gruppen", "Alle"]), valign=Gtk.Align.CENTER,
                                  margin_end=12)
        self.scope.connect("notify::selected", lambda *_: self.filter.changed(Gtk.FilterChange.DIFFERENT))
        self.store = Gio.ListStore(item_type=Item)
        self.filter = Gtk.CustomFilter.new(self.matches)
        self.filtered = Gtk.FilterListModel(model=self.store, filter=self.filter)
        view = pupil_view(self.filtered, self.reset)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        bar = Gtk.Box()
        bar.append(self.search)
        bar.append(self.scope)
        box.append(bar)
        box.append(Gtk.ScrolledWindow(child=view, vexpand=True))
        self.stack = Gtk.Stack()
        self.stack.add_named(box, "list")
        self.message = Adw.StatusPage(icon_name="dialog-password-symbolic")
        self.stack.add_named(self.message, "message")
        toolbar = Adw.ToolbarView(content=self.stack)
        toolbar.add_top_bar(header)
        self.toasts.set_child(toolbar)
        self.set_content(self.toasts)
        self.load()

    def matches(self, item):
        pupil = item.data
        if self.scope.get_selected() == 0 and not set(pupil["groups"]) & set(self.own_groups):
            return False
        return pupil_matches(pupil, self.search.get_text())

    def load(self):
        def loaded(answer):
            if answer.get("result") != "ok":
                self.message.set_title("Nicht als Lehrer:in angemeldet" if answer.get("result") in
                                       ("signed_out", "refused") else "Schulserver nicht erreichbar")
                self.stack.set_visible_child_name("message")
                self.write_report(answer.get("result"))
                return
            self.pupils = answer["pupils"]
            self.own_groups = answer.get("own_groups", [])
            self.scope.set_selected(0 if self.own_groups else 1)
            self.store.remove_all()
            for pupil in self.pupils:
                self.store.append(Item(pupil))
            self.stack.set_visible_child_name("list")
            if self.reset_name:
                pupil = next((p for p in self.pupils if p["username"] == self.reset_name), None)
                self.reset_name = None
                if pupil:
                    self.reset(pupil)
                    return
            self.write_report("ok")
        background(lambda: self.ask_helper({"command": "pupils"}), loaded)

    def reset(self, pupil):
        def done(answer):
            if answer.get("result") != "ok":
                self.toasts.add_toast(Adw.Toast(title="Nicht erlaubt" if answer.get("result") == "refused"
                                                else "Schulserver nicht erreichbar"))
                self.write_report(answer.get("result"))
                return
            self.last_reset = {"username": pupil["username"], "password": answer["password"]}
            password_dialog(self, answer.get("display_name") or pupil["display_name"], answer["password"])
            self.write_report("ok")
        background(lambda: self.ask_helper({"command": "reset", "account": pupil["id"]}, ), done)

    def write_report(self, result):
        if not self.report_file:
            return
        import json
        with open(self.report_file, "w", encoding="utf-8") as f:
            json.dump({"result": result, "pupils": self.pupils, "reset": self.last_reset,
                       "scope": ["own", "all"][self.scope.get_selected()],
                       "shown": [self.filtered.get_item(i).data["username"] for i in range(self.filtered.get_n_items())]},
                      f, ensure_ascii=False)
