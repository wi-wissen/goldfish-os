"""Darstellung: the appearance of a person signed in to the school server
(docs/SPEC.md, "Appearance of a signed-in person"). Used by Meine Dateien
(netdrives/goldfish-netdrives) in the session of the shared account schule.

Exactly four things, stored with the account on the server
(goldfish_accounts.check_appearance) and nothing else:

    style       "light" | "dark"        org.gnome.desktop.interface color-scheme
    accent      GNOME's nine colours    org.gnome.desktop.interface accent-color
    wallpaper   "school" | an id of the selection in /usr/share/backgrounds/goldfish
    mouse_speed, touchpad_speed         org.gnome.desktop.peripherals.{mouse,touchpad} speed

A key that is missing is the school's default. While a person is signed in,
these values are theirs wherever they are changed: in the window
"Darstellung", or in GNOME Settings for style, accent colour and the
pointer speeds (Appearance gives the wallpaper no choice: schule cannot
change it, config/dconf/schule.d/locks/). AccountAppearance applies
style, accent colour and speeds in the session's own settings (the dconf
user database, which the reset at boot deletes), notices every change of
them and stores it on the server; the wallpaper is applied by the device's
sign-in helper (server/goldfish-server-session) as a dconf system
database. At the sign-out the four go back to the school's defaults.
"""

import json
import os
import sys

WALLPAPER_DIR = "/usr/share/backgrounds/goldfish"
SCHOOL_WALLPAPER = "/run/goldfish/wallpaper.jpg"
# The window's own application id: its desktop entry
# (io.github.wi_wissen.GoldfishOS.Appearance.desktop) gives the taskbar,
# the dock and Alt+Tab its name and icon instead of those of Meine Dateien.
APP_ID = "io.github.wi_wissen.GoldfishOS.Appearance"
# The keys kept in the session's settings: (field, schema, key).
KEYS = [("style", "org.gnome.desktop.interface", "color-scheme"),
        ("accent", "org.gnome.desktop.interface", "accent-color"),
        ("mouse_speed", "org.gnome.desktop.peripherals.mouse", "speed"),
        ("touchpad_speed", "org.gnome.desktop.peripherals.touchpad", "speed")]
SAVE_DELAY = 800   # ms after the last change (a slider sends many)


def wallpapers():
    """The selection of the image: [{"id", "file", "thumbnail", "name"}]."""
    try:
        with open(os.path.join(WALLPAPER_DIR, "wallpapers.json"), encoding="utf-8") as f:
            items = json.load(f)
        return [i for i in items if isinstance(i, dict) and {"id", "file", "thumbnail"} <= set(i)]
    except (OSError, ValueError):
        return []


class AccountAppearance:
    """Style, accent colour and pointer speeds of the signed-in person in
    the session's settings, and their changes stored on the server.

    SAVE(values, done) sends the whole appearance to the server through the
    sign-in helper and calls DONE(answer); ON_ERROR(text) reports a failed
    save; ON_CHANGE() tells an open window."""

    def __init__(self, Gio, GLib, save, on_error=None, on_change=None):
        self.Gio, self.GLib = Gio, GLib
        self.save, self.on_error, self.on_change = save, on_error, on_change
        self.settings = {}
        source = Gio.SettingsSchemaSource.get_default()
        for field, schema, key in KEYS:
            if source.lookup(schema, True) and source.lookup(schema, True).has_key(key):
                self.settings[field] = (Gio.Settings.new(schema), key)
        self.values = {}       # the person's appearance as the server keeps it
        self.effective = {}    # what the session shows now, per field
        self.handlers = []
        self.timer = 0
        self.active = False

    # --- Values ---------------------------------------------------------------

    def read(self, field, default=False):
        settings, key = self.settings[field]
        variant = settings.get_default_value(key) if default else settings.get_value(key)
        if field == "style":
            return "dark" if variant.get_string() == "prefer-dark" else "light"
        if field == "accent":
            return variant.get_string()
        return round(variant.get_double(), 2)

    def write(self, field, value):
        settings, key = self.settings[field]
        if field == "style":
            settings.set_string(key, "prefer-dark" if value == "dark" else "default")
        elif field == "accent":
            settings.set_string(key, value)
        else:
            settings.set_double(key, float(value))

    def get(self, field):
        if field == "wallpaper":
            return self.values.get("wallpaper", "school")
        return self.read(field) if field in self.settings else None

    def default(self, field):
        return self.read(field, default=True)

    # --- Sign-in and sign-out ---------------------------------------------------

    def start(self, values):
        """At the sign-in: the school's defaults, then the person's values."""
        self.stop()
        self.values = dict(values) if isinstance(values, dict) else {}
        for field, (settings, key) in self.settings.items():
            settings.reset(key)
            if field in self.values:
                try:
                    self.write(field, self.values[field])
                except (TypeError, ValueError):
                    pass
        self.effective = {field: self.read(field) for field in self.settings}
        for field, (settings, key) in self.settings.items():
            self.handlers.append((settings, settings.connect(f"changed::{key}", self.on_setting, field)))
        self.active = True

    def stop(self):
        """At the sign-out: back to the school's defaults (a pending change
        is still stored)."""
        if self.timer:
            self.GLib.source_remove(self.timer)
            self.timer = 0
            self.flush()
        for settings, handler in self.handlers:
            settings.disconnect(handler)
        self.handlers = []
        if self.active:
            for settings, key in self.settings.values():
                settings.reset(key)
        self.active = False
        self.values, self.effective = {}, {}

    # --- Changes ----------------------------------------------------------------

    def on_setting(self, _settings, _key, field):
        value = self.read(field)
        if value == self.effective.get(field):
            return   # our own change, or none
        self.effective[field] = value
        self.values[field] = value
        if self.on_change:
            self.on_change()
        if self.timer:
            self.GLib.source_remove(self.timer)
        self.timer = self.GLib.timeout_add(SAVE_DELAY, self.on_timer)

    def on_timer(self):
        self.timer = 0
        self.flush()
        return self.GLib.SOURCE_REMOVE

    def set(self, field, value):
        """A choice in the window."""
        if field == "wallpaper":
            self.values["wallpaper"] = value
            self.flush()
        elif field in self.settings:
            self.write(field, value)   # on_setting stores it

    def flush(self):
        if not self.active:
            return

        def done(answer):
            if answer.get("result") != "ok" and self.on_error:
                self.on_error(answer)
        self.save(dict(self.values), done)


def own_app_id(window, app_id):
    """Give WINDOW the application id APP_ID on Wayland (GNOME Shell finds
    its desktop entry by it), not the id of the program it belongs to. Set
    once the window is shown; the shell follows the change."""
    try:
        import gi
        gi.require_version("GdkWayland", "4.0")
        from gi.repository import GdkWayland
    except (ImportError, ValueError):
        return

    def mapped(widget):
        surface = widget.get_surface()
        if isinstance(surface, GdkWayland.WaylandToplevel):
            surface.set_application_id(app_id)
    window.connect("map", mapped)


def show_window(app, look, tr, Adw, Gtk, Gdk, GdkPixbuf, GLib):
    """The window "Darstellung" of APP for LOOK (an AccountAppearance):
    Stil, Akzentfarbe, Hintergrund, Zeiger. Returns the window."""
    # The pickers are shared with Device setup (system/usr/lib/goldfish/,
    # next to this module).
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.append(here)
    import goldfish_pickers as pickers
    pickers.load_css()
    window = Adw.ApplicationWindow(application=app, title=tr("Appearance", "Darstellung"),
                                   default_width=620, default_height=900, icon_name="org.gnome.Settings")
    own_app_id(window, APP_ID)
    toasts = Adw.ToastOverlay()
    page = Adw.PreferencesPage()
    toasts.set_child(page)
    toolbar = Adw.ToolbarView(content=toasts)
    toolbar.add_top_bar(Adw.HeaderBar())
    window.set_content(toolbar)
    updaters = []

    # The wallpapers: the device's (the school's) first, then the selection.
    language = tr("en", "de")
    items = [{"id": "school", "name": tr("School", "Schule"),
              "texture": pickers.texture(SCHOOL_WALLPAPER, 480, 270)}]
    school_file = os.path.realpath(SCHOOL_WALLPAPER)
    for item in wallpapers():
        if os.path.realpath(os.path.join(WALLPAPER_DIR, item["file"])) == school_file:
            continue   # the device's default is a picture of the selection: shown once, as "school"
        names = item.get("name") or {}
        items.append({"id": item["id"], "name": names.get(language, item["id"]),
                      "texture": pickers.texture(os.path.join(WALLPAPER_DIR, item["thumbnail"]), 320, 180)})

    def current_texture():
        chosen = look.get("wallpaper")
        return next((i["texture"] for i in items if i["id"] == chosen), items[0]["texture"])

    # --- Stil ---------------------------------------------------------------------
    style_group = Adw.PreferencesGroup(title=tr("Style", "Stil"))
    options, preview_pictures = [], []
    for value, label in (("light", tr("Light", "Hell")), ("dark", tr("Dark", "Dunkel"))):
        content, picture = pickers.style_preview(value)
        preview_pictures.append(picture)
        options.append((value, label, content))
    styles, _checks, show_style = pickers.preview_cards(options, lambda v: look.set("style", v))
    style_group.add(pickers.card(styles))
    page.add(style_group)

    def update_style():
        show_style(look.get("style"))
        for picture in preview_pictures:
            picture.set_paintable(current_texture())
    updaters.append(update_style)

    # --- Akzentfarbe ----------------------------------------------------------------
    accent_group = Adw.PreferencesGroup(title=tr("Accent colour", "Akzentfarbe"))
    swatches, show_accent = pickers.accent_swatches(tr, lambda n: look.set("accent", n))
    accent_group.add(pickers.card(swatches))
    page.add(accent_group)
    updaters.append(lambda: show_accent(look.get("accent")))

    # --- Hintergrund ------------------------------------------------------------------
    wallpaper_group = Adw.PreferencesGroup(title=tr("Background", "Hintergrund"))
    flow, show_wallpaper = pickers.wallpaper_grid(items, lambda ident: (look.set("wallpaper", ident), refresh()))
    wallpaper_group.add(pickers.card(flow))
    page.add(wallpaper_group)
    updaters.append(lambda: show_wallpaper(look.get("wallpaper")))

    # --- Zeiger -----------------------------------------------------------------------
    pointer_group = Adw.PreferencesGroup(title=tr("Pointer", "Zeiger"))
    for field, english, german_name in (("mouse_speed", "Mouse speed", "Mausgeschwindigkeit"),
                                        ("touchpad_speed", "Touchpad speed", "Touchpad-Geschwindigkeit")):
        if look.get(field) is None:
            continue
        row, _scale, show_speed = pickers.speed_row(tr(english, german_name), look.default(field),
                                                    lambda value, f=field: look.set(f, value))
        pointer_group.add(row)
        updaters.append(lambda f=field, show=show_speed: show(look.get(f)))
    page.add(pointer_group)

    def refresh():
        for update in updaters:
            update()

    def failed(text):
        toasts.add_toast(Adw.Toast(title=text))

    window.refresh = refresh
    window.failed = failed
    refresh()
    window.present()
    return window
