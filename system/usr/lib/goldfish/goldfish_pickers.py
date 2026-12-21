"""Visual pickers shared by the window "Darstellung" (server/goldfish_appearance.py)
and the page Desktop of Device setup (goldfish-device-setup): preview cards
with a radio button below (style, layout), round accent colour buttons,
wallpaper thumbnails and pointer speed sliders.

Each picker returns its widget and a function that shows a value as chosen
without calling back; a choice by the user calls ON_CHOSEN(value).
"""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Adw, Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

# GNOME's accent colours (libadwaita's AdwAccentColor) in their order, with names.
ACCENTS = [("blue", "#3584e4", "Blue", "Blau"), ("teal", "#2190a4", "Teal", "Türkis"),
           ("green", "#3a944a", "Green", "Grün"), ("yellow", "#c88800", "Yellow", "Gelb"),
           ("orange", "#ed5b00", "Orange", "Orange"), ("red", "#e62d42", "Red", "Rot"),
           ("pink", "#d56199", "Pink", "Rosa"), ("purple", "#9141ac", "Purple", "Lila"),
           ("slate", "#6f8396", "Slate", "Schiefer")]

CSS = """
.goldfish-look-card { padding: 18px; }
.goldfish-look-preview { border-radius: 9px; outline: 3px solid transparent; outline-offset: 2px; }
.goldfish-look-preview.selected { outline-color: var(--accent-bg-color); }
.goldfish-look-preview-window { border-radius: 7px 7px 0 0; }
.goldfish-look-preview-window.light { background: #fafafb; }
.goldfish-look-preview-window.dark { background: #2e2e32; }
.goldfish-look-preview-window.plain { background: var(--window-bg-color); border-radius: 6px;
                                      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.35); }
.goldfish-look-preview-bar { min-height: 6px; border-radius: 3px; }
.light .goldfish-look-preview-bar { background: rgba(0, 0, 0, 0.14); }
.dark .goldfish-look-preview-bar { background: rgba(255, 255, 255, 0.18); }
.plain .goldfish-look-preview-bar { background: color-mix(in srgb, var(--window-fg-color) 16%, transparent); }
.goldfish-look-preview-pill { min-height: 10px; min-width: 34px; border-radius: 5px;
                              background: var(--accent-bg-color); }
.goldfish-look-preview-panel { background: rgba(0, 0, 0, 0.88); }
.goldfish-look-preview-dock { background: rgba(40, 40, 40, 0.85); border-radius: 7px; padding: 4px; }
.goldfish-look-preview-icon { min-width: 10px; min-height: 10px; border-radius: 3px;
                              background: rgba(255, 255, 255, 0.75); }
.goldfish-look-preview-icon.accent { background: var(--accent-bg-color); }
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

_css_loaded = []


def load_css():
    """The pickers' style, once per process."""
    if not _css_loaded:
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        _css_loaded.append(provider)


def texture(path, width, height):
    """A small texture of a picture, scaled while it is read (None if it
    cannot be read)."""
    try:
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, width, height, True)
    except GLib.Error:
        return None
    fmt = Gdk.MemoryFormat.R8G8B8A8 if pixbuf.get_has_alpha() else Gdk.MemoryFormat.R8G8B8
    return Gdk.MemoryTexture.new(pixbuf.get_width(), pixbuf.get_height(), fmt,
                                 pixbuf.read_pixel_bytes(), pixbuf.get_rowstride())


def card(child):
    """CHILD on a card, as the rows of a group."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.add_css_class("card")
    box.add_css_class("goldfish-look-card")
    box.append(child)
    return box


# --- Previews ----------------------------------------------------------------------

def _bars(window):
    for width, top in ((96, 18), (64, 0)):
        bar = Gtk.Box(halign=Gtk.Align.START, width_request=width, margin_start=14, margin_top=top)
        bar.add_css_class("goldfish-look-preview-bar")
        window.append(bar)


def style_preview(style):
    """A window in STYLE ("light" or "dark") over the wallpaper. Returns the
    preview's content and its picture (for the wallpaper)."""
    overlay = Gtk.Overlay()
    picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
    overlay.set_child(picture)
    win = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, halign=Gtk.Align.FILL,
                  valign=Gtk.Align.END, margin_start=26, margin_end=26, margin_top=22, height_request=102)
    win.add_css_class("goldfish-look-preview-window")
    win.add_css_class(style)
    _bars(win)
    pill = Gtk.Box(halign=Gtk.Align.END, valign=Gtk.Align.END, vexpand=True, margin_end=14, margin_bottom=14)
    pill.add_css_class("goldfish-look-preview-pill")
    win.append(pill)
    overlay.add_overlay(win)
    return overlay, picture


def _icons(box, count, size=10):
    for index in range(count):
        icon = Gtk.Box(width_request=size, height_request=size, valign=Gtk.Align.CENTER)
        icon.add_css_class("goldfish-look-preview-icon")
        if index == 1:
            icon.add_css_class("accent")
        box.append(icon)


def layout_preview(layout):
    """The desktop LAYOUT ("taskbar" or "dock") over the wallpaper: a window
    and the taskbar at the bottom, or the top bar and the dock. Returns the
    preview's content and its picture (for the wallpaper)."""
    overlay = Gtk.Overlay()
    picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
    overlay.set_child(picture)
    win = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, halign=Gtk.Align.CENTER,
                  valign=Gtk.Align.START, width_request=118, height_request=62,
                  margin_top=22 if layout == "taskbar" else 18)
    win.add_css_class("goldfish-look-preview-window")
    win.add_css_class("plain")
    _bars(win)
    overlay.add_overlay(win)
    if layout == "taskbar":
        panel = Gtk.Box(spacing=6, valign=Gtk.Align.END, height_request=18)
        panel.add_css_class("goldfish-look-preview-panel")
        inner = Gtk.Box(spacing=6, margin_start=6, hexpand=True)
        _icons(inner, 4)
        panel.append(inner)
        clock = Gtk.Box(width_request=22, height_request=5, valign=Gtk.Align.CENTER, margin_end=8)
        clock.add_css_class("goldfish-look-preview-icon")
        panel.append(clock)
        overlay.add_overlay(panel)
    else:
        top = Gtk.Box(valign=Gtk.Align.START, height_request=8)
        top.add_css_class("goldfish-look-preview-panel")
        overlay.add_overlay(top)
        dock = Gtk.Box(spacing=5, halign=Gtk.Align.CENTER, valign=Gtk.Align.END, margin_bottom=8)
        dock.add_css_class("goldfish-look-preview-dock")
        _icons(dock, 5, 12)
        overlay.add_overlay(dock)
    return overlay, picture


def preview_cards(options, on_chosen, width=200, height=124):
    """Previews side by side, each with a radio button below; OPTIONS are
    (value, label, content) with a content from style_preview or
    layout_preview. Returns the box, the radio buttons by value and a
    function that shows a value as chosen."""
    box = Gtk.Box(spacing=24, homogeneous=True, halign=Gtk.Align.CENTER)
    checks, frames = {}, {}
    quiet = [False]
    first = None
    for value, label, content in options:
        frame = Gtk.Overlay(width_request=width, height_request=height, overflow=Gtk.Overflow.HIDDEN)
        frame.add_css_class("goldfish-look-preview")
        frame.set_child(content)
        click = Gtk.GestureClick()
        click.connect("released", lambda *_a, v=value: checks[v].set_active(True))
        frame.add_controller(click)
        frame.set_cursor_from_name("pointer")
        check = Gtk.CheckButton(label=label, halign=Gtk.Align.CENTER)
        if first is None:
            first = check
        else:
            check.set_group(first)

        def toggled(button, v=value):
            for other, item in frames.items():
                (item.add_css_class if checks[other].get_active() else item.remove_css_class)("selected")
            if button.get_active() and not quiet[0]:
                on_chosen(v)
        check.connect("toggled", toggled)
        checks[value], frames[value] = check, frame
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        column.append(frame)
        column.append(check)
        box.append(column)

    def show(value):
        quiet[0] = True
        try:
            if value in checks:
                checks[value].set_active(True)
            for other, item in frames.items():
                (item.add_css_class if other == value else item.remove_css_class)("selected")
        finally:
            quiet[0] = False
    return box, checks, show


# --- Accent colours, wallpapers, speeds ------------------------------------------------

def accent_swatches(tr, on_chosen):
    """GNOME's nine accent colours as round buttons. Returns the box and a
    function that shows a colour as chosen."""
    box = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
    buttons, first = {}, None
    quiet = [False]
    for name, _color, english, german_name in ACCENTS:
        button = Gtk.ToggleButton(tooltip_text=tr(english, german_name), valign=Gtk.Align.CENTER)
        button.add_css_class("goldfish-look-swatch")
        button.add_css_class(name)
        button.set_child(Gtk.Image(icon_name="object-select-symbolic", visible=False))
        if first is None:
            first = button
        else:
            button.set_group(first)

        def toggled(b, n=name):
            b.get_child().set_visible(b.get_active())
            if b.get_active() and not quiet[0]:
                on_chosen(n)
        button.connect("toggled", toggled)
        buttons[name] = button
        box.append(button)

    def show(name):
        if name in buttons:
            quiet[0] = True
            try:
                buttons[name].set_active(True)
            finally:
                quiet[0] = False
    return box, show


def wallpaper_grid(items, on_chosen):
    """Thumbnails of wallpapers, four in a line; ITEMS are {"id", "name",
    "texture"}. Returns the grid and a function that shows an id as chosen."""
    flow = Gtk.FlowBox(min_children_per_line=4, max_children_per_line=4, homogeneous=True,
                       selection_mode=Gtk.SelectionMode.NONE, column_spacing=12, row_spacing=12)
    children = {}
    for item in items:
        overlay = Gtk.Overlay()
        picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True, width_request=118,
                              height_request=66, overflow=Gtk.Overflow.HIDDEN)
        picture.add_css_class("goldfish-look-thumb")
        if item.get("texture") is not None:
            picture.set_paintable(item["texture"])
        overlay.set_child(picture)
        mark = Gtk.Image(icon_name="object-select-symbolic", halign=Gtk.Align.END, valign=Gtk.Align.END,
                         visible=False)
        mark.add_css_class("goldfish-look-check")
        overlay.add_overlay(mark)
        child = Gtk.FlowBoxChild(child=overlay, tooltip_text=item["name"])
        child.update_property([Gtk.AccessibleProperty.LABEL], [item["name"]])
        child.add_css_class("goldfish-look-wallpaper")
        child.mark = mark
        child.wallpaper = item["id"]
        flow.append(child)
        children[item["id"]] = child

    def show(ident):
        if ident not in children and items:
            ident = items[0]["id"]
        for key, child in children.items():
            (child.add_css_class if key == ident else child.remove_css_class)("selected")
            child.mark.set_visible(key == ident)
    flow.connect("child-activated", lambda _f, child: (show(child.wallpaper), on_chosen(child.wallpaper)))
    return flow, show


def speed_row(title, default, on_chosen):
    """A row with a slider from -1 (slow) to 1 (fast), marked at DEFAULT.
    Returns the row and its scale (set_value does not call back while the
    returned function SHOW sets it)."""
    row = Adw.ActionRow(title=title)
    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -1.0, 1.0, 0.05)
    scale.set_draw_value(False)
    scale.set_size_request(300, -1)
    scale.set_valign(Gtk.Align.CENTER)
    scale.update_property([Gtk.AccessibleProperty.LABEL], [title])
    scale.add_mark(default, Gtk.PositionType.BOTTOM, None)
    quiet = [False]
    scale.connect("value-changed", lambda s: quiet[0] or on_chosen(round(s.get_value(), 2)))
    row.add_suffix(scale)

    def show(value):
        quiet[0] = True
        try:
            scale.set_value(value)
        finally:
            quiet[0] = False
    return row, scale, show
