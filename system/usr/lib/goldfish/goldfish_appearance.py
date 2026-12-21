"""Darstellung: the appearance of a signed-in person (docs/SPEC.md,
"Appearance of a signed-in person"). Used by Meine Dateien
(netdrives/goldfish-netdrives) in the session of the shared account schule.

Exactly these values and nothing else (FIELDS; clean() is the one check of
them, for the file and for every other caller):

    style       "light" | "dark"        org.gnome.desktop.interface color-scheme
    accent      GNOME's nine colours    org.gnome.desktop.interface accent-color
    wallpaper   "school" | an id of the selection in /usr/share/backgrounds/goldfish
    mouse_speed, touchpad_speed         org.gnome.desktop.peripherals.{mouse,touchpad} speed
    layout      "taskbar" | "dock"      the desktop layout (goldfish_config.LAYOUTS)

They are kept in one place for everyone: the file .goldfish.json in the
root of the person's own network drive (FILE_NAME; the drive "Persönlicher Ordner" of
the school server, or the drive marked "personal" in netdrives.json). Meine
Dateien reads it through the mounted drive as schule, and writes it back
there; the file is the person's, so it is hostile input (parse()). A key
that is missing or not valid is the device's default.

While a person is signed in, these values are theirs wherever they are
changed: in the window "Darstellung", or in GNOME Settings for style,
accent colour and the pointer speeds (Appearance gives the wallpaper no
choice: schule cannot change it, config/dconf/schule.d/locks/).
AccountAppearance applies style, accent colour and speeds in the session's
own settings (the dconf user database, which the reset at boot deletes),
notices every change of them and stores it; the wallpaper is applied by
the root helper goldfish-account-db as a dconf system database, which the
session's programs read again once notify_account_db() tells them. The
layout goes into the same database, switched in the running session by
LayoutSwitch; without one the device's layout holds. At the sign-out all
go back to the device's defaults.
"""

import json
import math
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goldfish_config as config  # noqa: E402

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


# The file on the person's own drive, and the most it may hold.
FILE_NAME = ".goldfish.json"
FILE_LIMIT = 4096
STYLES = config.STYLES
ACCENTS = config.ACCENTS
SPEEDS = ("mouse_speed", "touchpad_speed")
FIELDS = ("style", "accent", "wallpaper") + SPEEDS + ("layout",)


def wallpapers(directory=WALLPAPER_DIR):
    """The selection of the image: [{"id", "file", "thumbnail", "name"}]."""
    try:
        with open(os.path.join(directory, "wallpapers.json"), encoding="utf-8") as f:
            items = json.load(f)
        return [i for i in items if isinstance(i, dict) and {"id", "file", "thumbnail"} <= set(i)]
    except (OSError, ValueError, TypeError):
        return []


def clean_field(field, value, ids):
    """VALUE of FIELD if it is valid (a speed clamped to -1.0 .. 1.0), else
    None. IDS: the wallpaper ids of the selection."""
    if field == "style":
        return value if value in STYLES else None
    if field == "accent":
        return value if value in ACCENTS else None
    if field == "wallpaper":
        return value if isinstance(value, str) and (value == "school" or value in ids) else None
    if field == "layout":
        return value if value in config.LAYOUTS else None
    if field in SPEEDS:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            return None
        return round(min(1.0, max(-1.0, float(value))), 2)
    return None


def clean(values, ids=None):
    """The valid values of VALUES (a dict), each key on its own: unknown
    keys and values that are not valid are left out, so that the device's
    default holds for them. IDS: the wallpaper ids (default: the image's)."""
    if not isinstance(values, dict):
        return {}
    if ids is None:
        ids = {item["id"] for item in wallpapers()}
    result = {}
    for field in FIELDS:
        if field in values:
            value = clean_field(field, values[field], ids)
            if value is not None:
                result[field] = value
    return result


def parse(data, ids=None):
    """The values of the file's bytes DATA: at most FILE_LIMIT bytes of UTF-8
    with one JSON object (duplicate keys refused), cleaned by clean(). {}
    for anything else."""
    if not isinstance(data, (bytes, bytearray)) or len(data) > FILE_LIMIT:
        return {}

    def pairs(items):
        keys = [k for k, _v in items]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate key")
        return dict(items)

    def constant(_name):
        raise ValueError("not JSON")   # NaN, Infinity
    try:
        values = json.loads(bytes(data).decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    except (UnicodeDecodeError, ValueError, RecursionError):
        return {}
    return clean(values, ids)


def dump(values):
    """The file's bytes for VALUES (already clean)."""
    return (json.dumps({k: values[k] for k in FIELDS if k in values}, indent=1, ensure_ascii=False) + "\n").encode()


def wallpaper_file(wallpaper, directory=WALLPAPER_DIR):
    """The picture of a wallpaper id of the selection, or None ("school",
    anything else)."""
    for item in wallpapers(directory):
        if item.get("id") == wallpaper and isinstance(item.get("file"), str):
            path = os.path.join(directory, os.path.basename(item["file"]))
            return path if os.path.isfile(path) else None
    return None


# GNOME Shell's extensions (org.gnome.Shell.Extensions, GetExtensionInfo
# "state") and the cover of goldfish-desktop-start.
EXTENSIONS_BUS = ("org.gnome.Shell.Extensions", "/org/gnome/Shell/Extensions", "org.gnome.Shell.Extensions")
# The account's own dconf database (dconf's writer service).
USER_DB_BUS = ("ca.desrt.dconf", "/ca/desrt/dconf/Writer/user", "ca.desrt.dconf.Writer")
COVER_BUS = ("org.gnome.Shell", "/io/github/wi_wissen/GoldfishOS/DesktopStart",
             "io.github.wi_wissen.GoldfishOS.DesktopStart1")
ACTIVE, ERROR, DEACTIVATING, ACTIVATING = 1, 3, 7, 8
SWITCH_TIMEOUT = 15   # s to wait for each of the two steps
WALLPAPER_SCHEMA, WALLPAPER_PATH = "org.gnome.desktop.background", "/org/gnome/desktop/background/"
WALLPAPER_KEYS = ("picture-uri", "picture-uri-dark")


def poke(Gio, GLib, bus, values):
    """Makes the session's programs read the keys VALUES (dconf path:
    GLib.Variant) again. A new system database ("dconf update") only tells
    them that writability may have changed, not that values did: GNOME
    Shell would neither show a new wallpaper nor notice a new list of
    extensions. A change of the same keys in the session's own database
    does: each key is written there and reset at once (dconf's writer
    ignores a change that changes nothing, hence both). A locked key keeps
    the system databases' value throughout; for the others VALUES should be
    the value they get, which stays after the reset."""
    reset = dict.fromkeys(values)
    for changes in (values, reset):
        data = GLib.Variant("a{smv}", changes).get_data_as_bytes().get_data()
        bus.call_sync(*USER_DB_BUS, "Change", GLib.Variant("(ay)", (data,)),
                      None, Gio.DBusCallFlags.NONE, 5000, None)


def notify_account_db(Gio, GLib, answer):
    """After an ANSWER of the root helper goldfish-account-db that changed the wallpaper of
    the database goldfish-account ("account_db": ["50-account", ...]): the
    session shows it at once. The layout's keys ("60-layout") are
    LayoutSwitch's."""
    if "50-account" not in (answer.get("account_db") or ()):
        return
    settings = Gio.Settings.new(WALLPAPER_SCHEMA)
    poke(Gio, GLib, Gio.bus_get_sync(Gio.BusType.SESSION, None),
         {f"{WALLPAPER_PATH}{key}": settings.get_value(key) for key in WALLPAPER_KEYS})


class LayoutSwitch:
    """Switches the running session to a desktop layout (an account's own,
    or None: the device's), in this order: the screen is covered (the
    extension goldfish-desktop-start), the root helper goldfish-account-db writes the layout
    without its own extensions ("off") and the old layout's extensions go
    off, the helper writes the whole layout ("on") and the new layout's
    extensions come on, the cover fades out. GNOME Shell cannot be
    restarted on Wayland; turning extensions off and on is what it does at
    every lock screen.

    CALL(request) asks the root helper goldfish-account-db and returns its answer (it runs
    in a thread of its own); LOG(text) writes to the journal. apply() only
    queues: a choice made during a switch follows it."""

    def __init__(self, Gio, GLib, call, log):
        self.Gio, self.GLib, self.call, self.log = Gio, GLib, call, log
        self.lock = threading.Lock()
        self.wanted, self.queued, self.running = None, False, False
        self.target = None

    def apply(self, layout):
        with self.lock:
            self.wanted = layout if layout in config.LAYOUTS else None
            self.queued = True
            if self.running:
                return
            self.running = True
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            with self.lock:
                if not self.queued:
                    self.running = False
                    return
                layout, self.queued = self.wanted, False
            try:
                self.switch(layout)
            except Exception as error:   # noqa: BLE001 - the session must go on
                self.log(f"desktop layout not switched: {error}")

    def states(self, bus, uuids):
        result = {}
        for uuid in uuids:
            try:
                info = bus.call_sync(*EXTENSIONS_BUS, "GetExtensionInfo", self.GLib.Variant("(s)", (uuid,)),
                                     None, self.Gio.DBusCallFlags.NONE, 5000, None).unpack()[0]
                result[uuid] = int(info.get("state", 0))
            except self.GLib.Error:
                result[uuid] = 0
        return result

    def wait(self, bus, uuids, done):
        """Waits until DONE(states) holds; returns the last states."""
        deadline = time.monotonic() + SWITCH_TIMEOUT
        while True:
            states = self.states(bus, uuids)
            if done(states) or time.monotonic() > deadline:
                return states
            time.sleep(0.1)

    def cover(self, bus, method):
        for _ in range(3):   # the extension is briefly gone while GNOME Shell turns others off
            try:
                bus.call_sync(*COVER_BUS, method, None, None, self.Gio.DBusCallFlags.NONE, 5000, None)
                return
            except self.GLib.Error:
                time.sleep(0.2)

    def helper(self, bus, layout, phase):
        answer = self.call({"command": "layout", "layout": layout, "phase": phase})
        if answer.get("result") != "ok":
            raise RuntimeError(f"the helper answered {answer.get('result')} to {phase}")
        self.notify(bus)

    def notify(self, bus):
        """Makes the session's programs read the layouts' keys again (poke),
        with the target layout's values."""
        values = {}
        for name in config.LAYOUTS:
            for path, text in config.layout_values(name):
                if name == (self.target or name) or path not in values:
                    values[path] = text
        variants = {}
        for path, text in values.items():
            try:
                variants[path] = self.GLib.Variant.parse(None, text, None, None)
            except self.GLib.Error:
                continue
        poke(self.Gio, self.GLib, bus, variants)

    def switch(self, layout):
        started = time.monotonic()
        marks = []

        def mark(what):
            marks.append(f"{what} {time.monotonic() - started:.2f}")
        target = layout or config.booted_layout()
        self.target = target
        own = {name: set(config.layout_extensions(name)) for name in config.LAYOUTS}
        shared = set.intersection(*own.values())
        wanted = own[target] - shared
        gone = set.union(*own.values()) - shared - wanted
        bus = self.Gio.bus_get_sync(self.Gio.BusType.SESSION, None)

        def is_on(states):
            return all(states[u] == ACTIVE for u in wanted) and \
                not any(states[u] in (ACTIVE, ACTIVATING, DEACTIVATING) for u in gone)
        if is_on(self.states(bus, wanted | gone)):
            self.helper(bus, layout, "on")    # the same layout: only the database (an account's or none)
            self.log(f"desktop layout {target}: already shown")
            return
        self.cover(bus, "Cover")
        mark("covered")
        try:
            self.helper(bus, layout, "off")
            mark("first step")
            states = self.wait(bus, gone, lambda s: not any(s[u] in (ACTIVE, ACTIVATING, DEACTIVATING)
                                                            for u in gone))
            mark("old off")
            still = [u for u in gone if states[u] in (ACTIVE, ACTIVATING, DEACTIVATING)]
            if still:
                raise RuntimeError(f"still on after the first step: {', '.join(sorted(still))}")
            self.helper(bus, layout, "on")
            mark("second step")
            states = self.wait(bus, wanted, lambda s: all(s[u] in (ACTIVE, ERROR) for u in wanted))
            mark("new on")
        finally:
            self.cover(bus, "Uncover")
        failed = [f"{u} ({states[u]})" for u in sorted(wanted) if states[u] != ACTIVE]
        if failed:
            raise RuntimeError(f"not on after the second step: {', '.join(failed)}")
        self.log(f"desktop layout {target}: switched in {time.monotonic() - started:.2f} s ({', '.join(marks)})")


class AccountAppearance:
    """Style, accent colour and pointer speeds of the signed-in person in
    the session's settings, and their changes stored in the file.

    SAVE(values, done) stores the whole appearance (the file on the own
    drive, and the wallpaper through the root helper) and calls
    DONE(answer); ON_ERROR(answer) reports a failed save; ON_CHANGE() tells
    an open window; LAYOUTS (a LayoutSwitch) switches the desktop layout."""

    def __init__(self, Gio, GLib, save, on_error=None, on_change=None, layouts=None):
        self.Gio, self.GLib = Gio, GLib
        self.save, self.on_error, self.on_change = save, on_error, on_change
        self.layouts = layouts
        self.settings = {}
        source = Gio.SettingsSchemaSource.get_default()
        for field, schema, key in KEYS:
            if source.lookup(schema, True) and source.lookup(schema, True).has_key(key):
                self.settings[field] = (Gio.Settings.new(schema), key)
        self.values = {}       # the person's appearance as the file keeps it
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
        if field == "layout":
            layout = self.values.get("layout")
            return layout if layout in config.LAYOUTS else config.booted_layout()
        return self.read(field) if field in self.settings else None

    def default(self, field):
        return self.read(field, default=True)

    # --- Sign-in and sign-out ---------------------------------------------------

    def start(self, values):
        """At the sign-in: the device's defaults, then the person's values."""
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
        if self.layouts:
            self.layouts.apply(self.values.get("layout"))

    def stop(self):
        """At the sign-out: back to the device's defaults (a pending change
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
            if self.layouts:
                self.layouts.apply(None)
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
        elif field == "layout" and value in config.LAYOUTS:
            self.values["layout"] = value
            self.flush()
            if self.layouts:
                self.layouts.apply(value)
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


def window_height(Gdk, natural=1200):
    """The window's height: what it needs (NATURAL), at most the screen's
    height without room for the panels of both layouts (the window manager
    keeps it inside the work area anyway); the rest scrolls."""
    try:
        monitors = Gdk.Display.get_default().get_monitors()
        height = monitors.get_item(0).get_geometry().height
    except (AttributeError, TypeError):
        return 900
    return max(480, min(natural, height - 100))


def show_window(app, look, tr, Adw, Gtk, Gdk, GdkPixbuf, GLib):
    """The window "Darstellung" of APP for LOOK (an AccountAppearance):
    Stil, Anordnung, Akzentfarbe, Hintergrund, Zeiger, on one page that
    applies at once. Returns the window."""
    # The pickers are shared with Device setup (system/usr/lib/goldfish/,
    # next to this module).
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.append(here)
    import goldfish_pickers as pickers
    pickers.load_css()
    window = Adw.ApplicationWindow(application=app, title=tr("Appearance", "Darstellung"),
                                   default_width=620, default_height=window_height(Gdk),
                                   icon_name="org.gnome.Settings")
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

    # --- Anordnung ------------------------------------------------------------------
    layout_group = Adw.PreferencesGroup(title=tr("Layout", "Anordnung"))
    options, layout_pictures = [], []
    for value, label in (("taskbar", tr("Taskbar", "Taskleiste")), ("dock", tr("Dock", "Dock"))):
        content, picture = pickers.layout_preview(value)
        layout_pictures.append(picture)
        options.append((value, label, content))
    layouts, _checks, show_layout = pickers.preview_cards(options, lambda v: look.set("layout", v))
    layout_group.add(pickers.card(layouts))
    page.add(layout_group)

    def update_layout():
        show_layout(look.get("layout"))
        for picture in layout_pictures:
            picture.set_paintable(current_texture())
    updaters.append(update_layout)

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
