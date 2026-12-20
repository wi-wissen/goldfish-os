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

WALLPAPER_DIR = "/usr/share/backgrounds/goldfish"
SCHOOL_WALLPAPER = "/run/goldfish/wallpaper.jpg"
# GNOME's accent colours (libadwaita's AdwAccentColor) in their order, with names.
ACCENTS = [("blue", "#3584e4", "Blue", "Blau"), ("teal", "#2190a4", "Teal", "Türkis"),
           ("green", "#3a944a", "Green", "Grün"), ("yellow", "#c88800", "Yellow", "Gelb"),
           ("orange", "#ed5b00", "Orange", "Orange"), ("red", "#e62d42", "Red", "Rot"),
           ("pink", "#d56199", "Pink", "Rosa"), ("purple", "#9141ac", "Purple", "Lila"),
           ("slate", "#6f8396", "Slate", "Schiefer")]
# The keys kept in the session's settings: (field, schema, key).
KEYS = [("style", "org.gnome.desktop.interface", "color-scheme"),
        ("accent", "org.gnome.desktop.interface", "accent-color"),
        ("mouse_speed", "org.gnome.desktop.peripherals.mouse", "speed"),
        ("touchpad_speed", "org.gnome.desktop.peripherals.touchpad", "speed")]
SAVE_DELAY = 800   # ms after the last change (a slider sends many)

CSS = """
.goldfish-look-card { padding: 18px; }
.goldfish-look-preview { border-radius: 9px; outline: 3px solid transparent; outline-offset: 2px; }
.goldfish-look-preview.selected { outline-color: var(--accent-bg-color); }
.goldfish-look-preview-window { border-radius: 7px 7px 0 0; }
.goldfish-look-preview-window.light { background: #fafafb; }
.goldfish-look-preview-window.dark { background: #2e2e32; }
.goldfish-look-preview-bar { min-height: 6px; border-radius: 3px; }
.light .goldfish-look-preview-bar { background: rgba(0, 0, 0, 0.14); }
.dark .goldfish-look-preview-bar { background: rgba(255, 255, 255, 0.18); }
.goldfish-look-preview-pill { min-height: 10px; min-width: 34px; border-radius: 5px;
                              background: var(--accent-bg-color); }
button.goldfish-look-swatch { min-width: 36px; min-height: 36px; padding: 0; border-radius: 9999px;
                              color: white; box-shadow: none; }
.goldfish-look-thumb { border-radius: 8px; }
flowboxchild.goldfish-look-wallpaper { padding: 0; border-radius: 10px; outline: 3px solid transparent;
                                       outline-offset: 2px; background: none; }
flowboxchild.goldfish-look-wallpaper.selected { outline-color: var(--accent-bg-color); }
.goldfish-look-check { background: var(--accent-bg-color); color: white; border-radius: 9999px;
                       padding: 3px; margin: 6px; }
""" + "".join(f"button.goldfish-look-swatch.{name} {{ background: {color}; }}\n"
              for name, color, _en, _de in ACCENTS)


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


def show_window(app, look, tr, Adw, Gtk, Gdk, GdkPixbuf, GLib):
    """The window "Darstellung" of APP for LOOK (an AccountAppearance):
    Stil, Akzentfarbe, Hintergrund, Zeiger. Returns the window."""
    display = Gdk.Display.get_default()
    if not getattr(app, "_goldfish_look_css", None):
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        app._goldfish_look_css = provider

    window = Adw.ApplicationWindow(application=app, title=tr("Appearance", "Darstellung"),
                                   default_width=620, default_height=900)
    toasts = Adw.ToastOverlay()
    page = Adw.PreferencesPage()
    toasts.set_child(page)
    toolbar = Adw.ToolbarView(content=toasts)
    toolbar.add_top_bar(Adw.HeaderBar())
    window.set_content(toolbar)
    updating = [False]
    updaters = []

    def card(child):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.add_css_class("card")
        box.add_css_class("goldfish-look-card")
        box.append(child)
        return box

    def texture(path, width, height):
        """A small texture of a picture, scaled while it is read."""
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, width, height, True)
        except GLib.Error:
            return None
        fmt = Gdk.MemoryFormat.R8G8B8A8 if pixbuf.get_has_alpha() else Gdk.MemoryFormat.R8G8B8
        return Gdk.MemoryTexture.new(pixbuf.get_width(), pixbuf.get_height(), fmt,
                                     pixbuf.read_pixel_bytes(), pixbuf.get_rowstride())

    # The wallpapers: the school's first, then the selection.
    language = tr("en", "de")
    items = [{"id": "school", "name": tr("School", "Schule"), "texture": texture(SCHOOL_WALLPAPER, 480, 270),
              "file": SCHOOL_WALLPAPER}]
    for item in wallpapers():
        names = item.get("name") or {}
        items.append({"id": item["id"], "name": names.get(language, item["id"]),
                      "texture": texture(os.path.join(WALLPAPER_DIR, item["thumbnail"]), 320, 180),
                      "file": os.path.join(WALLPAPER_DIR, item["file"])})

    def current_texture():
        chosen = look.get("wallpaper")
        return next((i["texture"] for i in items if i["id"] == chosen), items[0]["texture"])

    # --- Stil ---------------------------------------------------------------------
    style_group = Adw.PreferencesGroup(title=tr("Style", "Stil"))
    styles = Gtk.Box(spacing=24, homogeneous=True, halign=Gtk.Align.CENTER)
    style_checks, previews, preview_pictures = {}, {}, []
    first_check = None
    for value, label in (("light", tr("Light", "Hell")), ("dark", tr("Dark", "Dunkel"))):
        preview = Gtk.Overlay(width_request=200, height_request=124, overflow=Gtk.Overflow.HIDDEN)
        preview.add_css_class("goldfish-look-preview")
        picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
        preview_pictures.append(picture)
        preview.set_child(picture)
        win = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, halign=Gtk.Align.FILL,
                      valign=Gtk.Align.END, margin_start=26, margin_end=26, margin_top=22,
                      height_request=102)
        win.add_css_class("goldfish-look-preview-window")
        win.add_css_class(value)
        for width, top in ((96, 18), (64, 0)):
            bar = Gtk.Box(halign=Gtk.Align.START, width_request=width, margin_start=14, margin_top=top)
            bar.add_css_class("goldfish-look-preview-bar")
            win.append(bar)
        pill = Gtk.Box(halign=Gtk.Align.END, valign=Gtk.Align.END, vexpand=True, margin_end=14, margin_bottom=14)
        pill.add_css_class("goldfish-look-preview-pill")
        win.append(pill)
        preview.add_overlay(win)
        click = Gtk.GestureClick()
        click.connect("released", lambda *_a, v=value: style_checks[v].set_active(True))
        preview.add_controller(click)
        preview.set_cursor_from_name("pointer")
        check = Gtk.CheckButton(label=label, halign=Gtk.Align.CENTER)
        if first_check is None:
            first_check = check
        else:
            check.set_group(first_check)
        check.connect("toggled", lambda c, v=value: c.get_active() and not updating[0] and look.set("style", v))
        style_checks[value], previews[value] = check, preview
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        column.append(preview)
        column.append(check)
        styles.append(column)
    style_group.add(card(styles))
    page.add(style_group)

    def update_style():
        chosen = look.get("style")
        style_checks[chosen].set_active(True)
        for value, preview in previews.items():
            (preview.add_css_class if value == chosen else preview.remove_css_class)("selected")
        for picture in preview_pictures:
            picture.set_paintable(current_texture())
    updaters.append(update_style)

    # --- Akzentfarbe ----------------------------------------------------------------
    accent_group = Adw.PreferencesGroup(title=tr("Accent colour", "Akzentfarbe"))
    swatches = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
    accent_buttons, first_button = {}, None
    for name, _color, english, german_name in ACCENTS:
        button = Gtk.ToggleButton(tooltip_text=tr(english, german_name), valign=Gtk.Align.CENTER)
        button.add_css_class("goldfish-look-swatch")
        button.add_css_class(name)
        button.set_child(Gtk.Image(icon_name="object-select-symbolic", visible=False))
        if first_button is None:
            first_button = button
        else:
            button.set_group(first_button)

        def toggled(b, n=name):
            b.get_child().set_visible(b.get_active())
            if b.get_active() and not updating[0]:
                look.set("accent", n)
        button.connect("toggled", toggled)
        accent_buttons[name] = button
        swatches.append(button)
    accent_group.add(card(swatches))
    page.add(accent_group)

    def update_accent():
        button = accent_buttons.get(look.get("accent"))
        if button:
            button.set_active(True)
    updaters.append(update_accent)

    # --- Hintergrund ------------------------------------------------------------------
    wallpaper_group = Adw.PreferencesGroup(title=tr("Background", "Hintergrund"))
    flow = Gtk.FlowBox(min_children_per_line=4, max_children_per_line=4, homogeneous=True,
                       selection_mode=Gtk.SelectionMode.NONE, column_spacing=12, row_spacing=12)
    children = {}
    for item in items:
        overlay = Gtk.Overlay()
        picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True, width_request=118,
                              height_request=66, overflow=Gtk.Overflow.HIDDEN)
        picture.add_css_class("goldfish-look-thumb")
        if item["texture"] is not None:
            picture.set_paintable(item["texture"])
        overlay.set_child(picture)
        mark = Gtk.Image(icon_name="object-select-symbolic", halign=Gtk.Align.END, valign=Gtk.Align.END,
                         visible=False)
        mark.add_css_class("goldfish-look-check")
        overlay.add_overlay(mark)
        child = Gtk.FlowBoxChild(child=overlay, tooltip_text=item["name"])
        child.add_css_class("goldfish-look-wallpaper")
        child.mark = mark
        child.wallpaper = item["id"]
        flow.append(child)
        children[item["id"]] = child
    flow.connect("child-activated", lambda _f, child: (look.set("wallpaper", child.wallpaper), refresh()))
    wallpaper_group.add(card(flow))
    page.add(wallpaper_group)

    def update_wallpaper():
        chosen = look.get("wallpaper")
        if chosen not in children:
            chosen = "school"
        for ident, child in children.items():
            (child.add_css_class if ident == chosen else child.remove_css_class)("selected")
            child.mark.set_visible(ident == chosen)
    updaters.append(update_wallpaper)

    # --- Zeiger -----------------------------------------------------------------------
    pointer_group = Adw.PreferencesGroup(title=tr("Pointer", "Zeiger"))
    scales = {}
    for field, english, german_name in (("mouse_speed", "Mouse speed", "Mausgeschwindigkeit"),
                                        ("touchpad_speed", "Touchpad speed", "Touchpad-Geschwindigkeit")):
        if look.get(field) is None:
            continue
        row = Adw.ActionRow(title=tr(english, german_name))
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -1.0, 1.0, 0.05)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.set_size_request(260, -1)
        scale.set_valign(Gtk.Align.CENTER)
        scale.add_mark(look.default(field), Gtk.PositionType.BOTTOM, None)
        scale.connect("value-changed", lambda s, f=field: not updating[0] and look.set(f, round(s.get_value(), 2)))
        row.add_suffix(scale)
        pointer_group.add(row)
        scales[field] = scale
    page.add(pointer_group)

    def update_pointer():
        for field, scale in scales.items():
            scale.set_value(look.get(field))
    updaters.append(update_pointer)

    def refresh():
        updating[0] = True
        try:
            for update in updaters:
                update()
        finally:
            updating[0] = False

    def failed(text):
        toasts.add_toast(Adw.Toast(title=text))

    window.refresh = refresh
    window.failed = failed
    refresh()
    window.present()
    return window
