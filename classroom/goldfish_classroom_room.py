"""The app Klassenraum (goldfish-classroom): what it does with the devices of
a room besides looking and locking. Used by the window (ClassroomWindow,
attribute "controls").

For all devices of the room: the pane "Alle Geräte" (goldfish_classroom_sidebar.py)
or, while it is hidden or the window is narrow, the header's menu "Geräte"
("Devices") with the same entries:
    seven switches: Bildschirme gesperrt, Internet gesperrt, Webfilter (with a
    gear for its settings, goldfish_classroom_webfilter_app.py), Netzlaufwerke
    gesperrt, LocalSend gesperrt, USB-Sticks gesperrt, Mediengeräte gesperrt
    Bildschirm zeigen · Im Fenster zeigen, or Zeigen beenden
    Alle Meldungen entfernen
    Alle Geräte einschalten · Alle Geräte neu starten · Alle Geräte ausschalten
A switch always sets every device of the room: on, also devices that come
(back) later; off, also devices that were set one by one.
Tile (right click or its menu), for one device, after Ansehen, Steuern,
Sperren and Entsperren (goldfish-classroom): the blocks (check items),
Bildschirm zeigen, Im Fenster zeigen or Zeigen beenden
(goldfish_classroom_show_app.py), Meldung entfernen, Einschalten, Neu starten,
Ausschalten. The large view's menu has the same for its device
(device_menu, with the tile's actions).

- Restarting and switching off ask first (the device does it at once,
  even if a program holds it up; unsaved work is lost).
- Switching on: Wake-on-LAN, by the root helper, for devices it has seen
  before (goldfish_classroom_wol.py). Such a device has a tile while it is
  off ("Ausgeschaltet oder nicht im Netz") with a button "Einschalten".
- The blocks are states: they stay until switched off again or
  until the device restarts. A small mark in the tile's caption shows them.
  While the room's switch is on, a device that comes (back) into the room
  gets the block again, with a message.
- A tablet with Android offers other things (goldfish_classroom.FEATURES,
  ANDROID_FEATURES): its menus have no "Ausschalten" and "Einschalten", but
  "Zurücksetzen" (without a restart) and "Apps einschränken …" (for some
  time, goldfish_classroom_kiosk_app.py). The entries for all tablets are
  there while the room has one. The counts leave a device out that does not
  offer the block.
- Signs ("Melden"): a badge at the top right of the picture with the place
  in the order ("1.", "2." …) and the sign's icon; a click on it takes it
  away.
"""

import os
import sys
import time

from gi.repository import Adw, Gio, GLib, Gtk, Pango

sys.path.insert(0, "/usr/lib/goldfish")
import goldfish_classroom as gc  # noqa: E402
import goldfish_classroom_kiosk_app as kiosk_app  # noqa: E402
import goldfish_classroom_show_app as show_app  # noqa: E402
import goldfish_classroom_signs as signs  # noqa: E402
import goldfish_classroom_webfilter as webfilter  # noqa: E402
import goldfish_classroom_webfilter_app as webfilter_app  # noqa: E402
from goldfish_common import tr  # noqa: E402

CSS = """
.classroom-sign { background-color: #FFB000; color: #1B2B4B; border-radius: 999px; padding: 1px 8px 1px 6px;
                  font-weight: bold; min-height: 0; font-feature-settings: "tnum"; }
.classroom-sign:hover { background-color: #ffc23d; }
.classroom-blocked { color: #C75F06; }
.classroom-wake { padding: 2px 12px; min-height: 0; }
.classroom-switch-row { padding: 4px 6px; }
"""

BLOCKS = (
    # key, icon, tile menu label, mark tooltip, toast after a device came back
    ("internet", "network-offline-symbolic", ("Internet blocked", "Internet gesperrt"),
     ("Internet is blocked", "Internet ist gesperrt"),
     ("{}: internet blocked again", "{}: Internet wieder gesperrt")),
    # The web filter, added on 22 Dec 2026.
    ("webfilter", "io.github.wi_wissen.GoldfishOS.Classroom-webfilter-symbolic",
     ("Web filter", "Webfilter"),
     ("Web filter is on", "Webfilter ist an"),
     ("{}: web filter on again", "{}: Webfilter wieder an")),
    ("drives", "io.github.wi_wissen.GoldfishOS.Classroom-drives-locked-symbolic",
     ("Network drives locked", "Netzlaufwerke gesperrt"),
     ("Network drives are locked", "Netzlaufwerke sind gesperrt"),
     ("{}: network drives locked again", "{}: Netzlaufwerke wieder gesperrt")),
    # LocalSend, a switch of its own since 21 Dec 2026.
    ("localsend", "io.github.wi_wissen.GoldfishOS.Classroom-localsend-locked-symbolic",
     ("LocalSend blocked", "LocalSend gesperrt"),
     ("LocalSend is blocked", "LocalSend ist gesperrt"),
     ("{}: LocalSend blocked again", "{}: LocalSend wieder gesperrt")),
    # Removable storage and media devices (MTP/PTP), added on 19 Dec 2026.
    ("storage", "io.github.wi_wissen.GoldfishOS.Classroom-storage-locked-symbolic",
     ("USB sticks blocked", "USB-Sticks gesperrt"),
     ("USB sticks are blocked", "USB-Sticks sind gesperrt"),
     ("{}: USB sticks blocked again", "{}: USB-Sticks wieder gesperrt")),
    ("media", "io.github.wi_wissen.GoldfishOS.Classroom-media-locked-symbolic",
     ("Media devices blocked", "Mediengeräte gesperrt"),
     ("Media devices are blocked", "Mediengeräte sind gesperrt"),
     ("{}: media devices blocked again", "{}: Mediengeräte wieder gesperrt")),
)
BLOCK_KEYS = tuple(block[0] for block in BLOCKS)


# What a device that comes back gets again if this app wants it (the room's
# switch or "Alle sperren", or the tile's menu): key, words for the message.
REAPPLY = (("locked", ("locked again", "wieder gesperrt")),
           ("internet", ("internet blocked again", "Internet wieder gesperrt")),
           ("webfilter", ("web filter on again", "Webfilter wieder an")),
           ("drives", ("network drives locked again", "Netzlaufwerke wieder gesperrt")),
           ("localsend", ("LocalSend blocked again", "LocalSend wieder gesperrt")),
           ("storage", ("USB sticks blocked again", "USB-Sticks wieder gesperrt")),
           ("media", ("media devices blocked again", "Mediengeräte wieder gesperrt")))

# For all devices, only while the room has a tablet.
TABLET_ENTRIES = ((("Restrict apps …", "Apps einschränken …"), "kiosk-all"),
                  (("End restriction", "Einschränkung beenden"), "kiosk-end-all"),
                  (("Reset all tablets", "Alle Tablets zurücksetzen"), "reset-all"))


KIOSK_SECONDS = 4        # after that a tablet has said what it is restricted to


def now():
    """Seconds that go on while this computer sleeps."""
    return time.clock_gettime(time.CLOCK_BOOTTIME)


class KioskWish:
    """A restriction this app has asked for: WHAT (kiosk_app.Dialog; None:
    its end), until then (now()). confirmed: the device has said that it is
    in force."""

    def __init__(self, what, until):
        self.what, self.until, self.confirmed = what, until, False


# Every running app finds a device about a second after it wakes, and hardly
# anybody unlocks one by hand this soon: later the last thing that reached
# the device counts.
INSIST_SECONDS = 5
MAX_ICONS = 500   # 16 KiB each


def t(pair):
    return tr(*pair)


class RoomControls:
    def __init__(self, window):
        self.window = window
        self.flags = {}          # room -> {"locked": bool, block key: bool}: the switches
        self.room_kiosk = {}     # room -> KioskWish, also for a device that comes later
        self.touched = set()     # rooms whose switches were used (no adopting any more)
        self.lifting = {}        # name -> keys switched off here that the device has not said to be off (it may be asleep)
        self.insisting = {}      # name -> keys switched on here while the device was away, see insist()
        self.ending = set()      # names: the same for a restriction ended here
        self.known = {}          # name -> {"room", "seat"}: devices the helper has seen
        self.updating = False
        self.webfilter = webfilter.clean(webfilter.DEFAULT)   # its settings, from the helper
        self.android = None      # whether the room has a device that offers reset or kiosk
        self.toasts = []         # the messages shown (for the test hook)
        self.kiosk_dialog = None
        self.kiosk_icons = {}    # package or address -> texture, as long as the app runs
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(window.get_display(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        for name, callback in (("wake-all", lambda *_: self.wake(self.room_devices())),
                               ("reboot-all", lambda *_: self.power(self.room_devices(), "reboot", True)),
                               ("poweroff-all", lambda *_: self.power(self.room_devices(), "poweroff", True)),
                               ("clear-signs", lambda *_: self.clear_signs(self.room_devices())),
                               # Only for tablets (goldfish_classroom.ANDROID_FEATURES).
                               ("reset-all", lambda *_: self.reset(self.room_devices(), True)),
                               ("kiosk-all", lambda *_: self.open_kiosk(self.room_devices(), True)),
                               ("kiosk-end-all", lambda *_: self.kiosk(self.room_devices(), None, 0, True))):
            action = Gio.SimpleAction(name=name)
            action.connect("activate", callback)
            window.add_action(action)

    # --- Helpers ----------------------------------------------------------------------

    def room_devices(self):
        return list(self.window.devices.values())

    def room_flags(self):
        return self.flags.setdefault(self.window.room, dict.fromkeys(("locked",) + BLOCK_KEYS, False))

    def effective(self, device, key):
        want = device.want.get(key)
        return self.room_flags()[key] if want is None else want

    def command(self, key, on):
        """The message to a device that switches KEY (locked or one of BLOCK_KEYS)."""
        if key == "locked":
            return {"cmd": "lock" if on else "unlock"}
        if key == "webfilter" and on:
            return {"cmd": key, "on": on, "settings": self.webfilter}
        return {"cmd": key, "on": on}

    # The feature a command belongs to where it is not the command itself.
    FEATURE = {"unlock": "lock", "clear-sign": "sign", "kiosk-icons": "kiosk"}

    def switch(self, device, key, on):
        """Switches KEY of DEVICE. What is switched off while the device is
        away (asleep, no Wi-Fi) is sent when it is back, see on_state."""
        lifting = self.lifting.setdefault(device.name, set())
        insisting = self.insisting.setdefault(device.name, set())
        if on:
            lifting.discard(key)
        else:
            lifting.add(key)
        if on and device.connection != "connected":
            insisting.add(key)
        else:
            insisting.discard(key)
        self.send(device, self.command(key, on))

    def send(self, device, message):
        """Sends MESSAGE if the device is connected and offers what it is for."""
        link = self.window.link
        cmd = message["cmd"]
        if link and device.connection == "connected" and \
                device.offers(message["action"] if cmd == "power" else self.FEATURE.get(cmd, cmd)):
            link.command(device, message)
            return True
        return False

    def can_wake(self, device):
        return device.offers("wake") and device.name in self.known and device.connection != "connected"

    def toast(self, text, notify=False, tag=None):
        self.toasts.append(text)
        self.window.toast(text, notify=notify, tag=tag)

    # --- The header bar: "Geräte" --------------------------------------------------------

    def devices_button(self):
        menu = Gio.Menu()
        switches = Gio.Menu()
        for key in ("locked",) + BLOCK_KEYS:
            item = Gio.MenuItem()
            item.set_attribute_value("custom", GLib.Variant("s", f"{key}-switch"))
            switches.append_item(item)
        menu.append_section(None, switches)
        menu.append_section(None, show_app.section("win"))
        rest = Gio.Menu()
        rest.append(tr("Remove all signs", "Alle Meldungen entfernen"), "win.clear-signs")
        menu.append_section(None, rest)
        self.tablets_menu = Gio.Menu()      # filled by sync_android()
        menu.append_section(None, self.tablets_menu)
        power = Gio.Menu()
        power.append(tr("Switch on all devices", "Alle Geräte einschalten"), "win.wake-all")
        power.append(tr("Restart all devices", "Alle Geräte neu starten"), "win.reboot-all")
        item = Gio.MenuItem.new(tr("Switch off all devices", "Alle Geräte ausschalten"), "win.poweroff-all")
        power.append_item(item)
        menu.append_section(None, power)
        self.devices_menu = menu
        self.popover = Gtk.PopoverMenu.new_from_model(menu)
        self.switches = {}
        self.switch_labels = []
        for key, label in (("locked", ("Screens locked", "Bildschirme gesperrt")),) + \
                tuple((block[0], block[2]) for block in BLOCKS):
            row = Gtk.Box(spacing=12, css_classes=["classroom-switch-row"])
            row.append(Gtk.Label(label=t(label), hexpand=True, xalign=0))
            self.switch_labels.append(t(label))
            if key == "webfilter":
                row.append(webfilter_app.gear(self.open_webfilter))
            switch = Gtk.Switch(valign=Gtk.Align.CENTER)
            switch.update_property([Gtk.AccessibleProperty.LABEL], [t(label)])
            switch.connect("notify::active", self.on_switch, key)
            row.append(switch)
            self.popover.add_child(row, f"{key}-switch")
            self.switches[key] = switch
        self.button = Gtk.MenuButton(label=tr("Devices", "Geräte"), popover=self.popover,
                                     always_show_arrow=True, tooltip_text=tr("All devices of the room",
                                                                             "Alle Geräte des Raums"))
        return self.button

    def sync_switches(self):
        self.updating = True
        for key, switch in self.switches.items():
            switch.set_active(self.room_flags()[key])
        self.updating = False
        self.sync_android()
        self.window.sidebar.refresh_soon()

    @staticmethod
    def offers(device, key):
        """Whether DEVICE offers the switch KEY (locked or one of BLOCK_KEYS)."""
        return device.offers("lock" if key == "locked" else key)

    def count(self, key):
        """For the pane "Alle Geräte": (devices with KEY in force, devices)
        among the connected devices of the room, or None while all of them
        agree with the room's switch (or none is connected). A device's own
        state counts, as it last said it (a switch just used shows the count
        until the devices have answered)."""
        connected = [d for d in self.room_devices() if d.connection == "connected" and self.offers(d, key)]
        on = sum(1 for d in connected if getattr(d, key))
        if not connected or on == (len(connected) if self.room_flags()[key] else 0):
            return None
        return on, len(connected)

    def on_switch(self, switch, _param, key):
        if self.updating:
            return
        self.set_room(key, switch.get_active())

    def set_room(self, key, on):
        """The room's switch: every device of the room, now and when it comes
        (back) while the switch is on."""
        self.touched.add(self.window.room)
        self.room_flags()[key] = on
        for device in self.room_devices():
            device.want[key] = None
            self.switch(device, key, on)
        self.sync_switches()

    def open_webfilter(self):
        """The gear beside the switch of the web filter."""
        self.popover.popdown()
        self.webfilter_dialog = webfilter_app.Dialog(self.webfilter, self.on_webfilter)
        self.webfilter_dialog.present(self.window)

    def on_webfilter(self, settings):
        """New settings: kept by the helper, and sent to the devices where
        the filter is on."""
        self.webfilter = webfilter.clean(settings)
        if self.window.link:
            self.window.link.send({"cmd": "webfilter", "settings": self.webfilter})
        for device in self.room_devices():
            if device.webfilter:
                self.send(device, self.command("webfilter", True))
        self.window.sidebar.refresh_soon()

    def lock(self, devices, locked, everyone=False):
        """Locks or unlocks DEVICES; EVERYONE: the whole room ("Alle
        sperren"), which also locks a device that comes (back) later. A
        locked device that restarts is locked again: a restart, also a hard
        power off, must not be a way out of the lock."""
        if everyone:
            self.set_room("locked", locked)
            return
        for device in devices:
            device.want["locked"] = locked
            self.switch(device, "locked", locked)

    # --- Tiles --------------------------------------------------------------------------

    @staticmethod
    def add_device_sections(menu, device):
        """The sections for one device (actions "tile.*"), only what it
        offers: blocks, showing the screen, sign, kiosk, power."""
        def section(*entries):
            part = Gio.Menu()
            for feature, label, action in entries:
                if device.offers(feature):
                    part.append(label, f"tile.{action}")
            if part.get_n_items():
                menu.append_section(None, part)
        section(*((key, t(label), key) for key, _icon, label, *_rest in BLOCKS))
        if device.offers("show"):
            menu.append_section(None, show_app.section("tile"))
        section(("sign", tr("Remove sign", "Meldung entfernen"), "clear-sign"))
        section(("kiosk", tr("Restrict apps …", "Apps einschränken …"), "kiosk"),
                ("kiosk", tr("End restriction", "Einschränkung beenden"), "kiosk-end"))
        section(("wake", tr("Switch on", "Einschalten"), "wake"), ("reset", tr("Reset", "Zurücksetzen"), "reset"),
                ("reboot", tr("Restart", "Neu starten"), "reboot"),
                ("poweroff", tr("Switch off", "Ausschalten"), "poweroff"))
        return menu

    def device_menu(self, device):
        """The menu of the large view: the device's actions besides looking
        and locking (the page has the tile's action group)."""
        return self.add_device_sections(Gio.Menu(), device)

    def extend_tile(self, tile, overlay, caption):
        device = tile.device
        for key, *_rest in BLOCKS:
            action = Gio.SimpleAction.new_stateful(key, None, GLib.Variant("b", False))
            action.connect("change-state", self.on_tile_block, device, key)
            tile.actions.add_action(action)
        self.window.shows.extend_tile(tile, caption)
        for name, callback in (("wake", lambda *_: self.wake([device])),
                               ("reboot", lambda *_: self.power([device], "reboot", False)),
                               ("poweroff", lambda *_: self.power([device], "poweroff", False)),
                               ("clear-sign", lambda *_: self.clear_signs([device])),
                               ("reset", lambda *_: self.reset([device], False)),
                               ("kiosk", lambda *_: self.open_kiosk([device])),
                               ("kiosk-end", lambda *_: self.kiosk([device], None, 0))):
            action = Gio.SimpleAction(name=name)
            action.connect("activate", callback)
            tile.actions.add_action(action)

        # The sign at the top right of the picture: a click takes it away.
        tile.sign_order = Gtk.Label()
        tile.sign_icon = Gtk.Image(pixel_size=16)
        box = Gtk.Box(spacing=3)
        box.append(tile.sign_order)
        box.append(tile.sign_icon)
        tile.sign_button = Gtk.Button(child=box, css_classes=["classroom-sign"], halign=Gtk.Align.END,
                                      valign=Gtk.Align.START, margin_end=6, margin_top=6, visible=False)
        tile.sign_button.connect("clicked", lambda _b: self.clear_signs([device]))
        overlay.add_overlay(tile.sign_button)
        # "Einschalten" on the tile of a device that is off.
        tile.wake_button = Gtk.Button(label=tr("Switch on", "Einschalten"),
                                      css_classes=["pill", "suggested-action", "classroom-wake"],
                                      halign=Gtk.Align.CENTER, valign=Gtk.Align.END, margin_bottom=8,
                                      visible=False)
        tile.wake_button.connect("clicked", lambda _b: self.wake([device]))
        overlay.add_overlay(tile.wake_button)
        # The marks of the blocks, in the caption next to the lock.
        tile.block_marks = {}
        after = tile.lock_icon
        for key, icon, _label, tooltip, _toast in reversed(BLOCKS):
            mark = Gtk.Image(icon_name=icon, css_classes=["classroom-blocked"], tooltip_text=t(tooltip),
                             visible=False)
            caption.insert_child_after(mark, after)
            tile.block_marks[key] = mark
        tile.kiosk_mark = Gtk.Image(icon_name="view-app-grid-symbolic", css_classes=["classroom-blocked"],
                                    visible=False)
        caption.insert_child_after(tile.kiosk_mark, after)
        tile.gap_mark = Gtk.Image(icon_name="dialog-warning-symbolic", css_classes=["warning"], visible=False)
        caption.insert_child_after(tile.gap_mark, tile.kiosk_mark)
        # What it is restricted to, beside the mark: the start page or the name of a list.
        tile.kiosk_label = Gtk.Label(css_classes=["caption"], ellipsize=Pango.EllipsizeMode.END, max_width_chars=16,
                                     visible=False)
        caption.insert_child_after(tile.kiosk_label, tile.kiosk_mark)

    def on_tile_block(self, action, value, device, key):
        on = value.get_boolean()
        action.set_state(value)
        device.want[key] = on
        self.switch(device, key, on)

    def update_tile(self, tile):
        device = tile.device
        connected = device.connection == "connected"
        for key, *_rest in BLOCKS:
            action = tile.actions.lookup_action(key)
            action.set_state(GLib.Variant("b", bool(getattr(device, key)) and connected))
            action.set_enabled(connected and device.offers(key))
            tile.block_marks[key].set_visible(bool(getattr(device, key)) and connected)
        for name in ("reboot", "poweroff", "reset", "kiosk"):
            tile.actions.lookup_action(name).set_enabled(connected and device.offers(name))
        restricted = kiosk_app.in_force(device) if connected else ""
        tile.actions.lookup_action("kiosk-end").set_enabled(bool(restricted))
        tile.kiosk_mark.set_visible(bool(restricted))
        tile.kiosk_mark.set_tooltip_text(tr("Restricted to: {}", "Eingeschränkt auf: {}").format(restricted))
        gaps = kiosk_app.gaps(device) if connected else ""
        tile.gap_mark.set_visible(bool(gaps))
        tile.gap_mark.set_tooltip_text(tr("Not completely blocked: {}", "Nicht vollständig gesperrt: {}").format(gaps))
        tile.kiosk_label.set_label(restricted)
        tile.kiosk_label.set_visible(bool(restricted) and (device.kiosk_home or bool(device.kiosk_set)))
        tile.actions.lookup_action("wake").set_enabled(self.can_wake(device))
        tile.actions.lookup_action("clear-sign").set_enabled(bool(device.sign) and connected)
        tile.wake_button.set_visible(self.can_wake(device) and device.connection in ("gone", "asleep"))
        self.window.shows.update_tile(tile)
        self.window.sidebar.refresh_soon()
        rank = self.rank(device)
        tile.sign_button.set_visible(rank is not None)
        if rank is not None:
            tile.sign_order.set_label(f"{rank}.")
            tile.sign_icon.set_from_icon_name(signs.icon_name(device.sign))
            label = signs.label(device.sign, tr)
            tile.sign_button.set_tooltip_text(tr("{}. {} (click to remove)", "{}. {} (Klick entfernt die Meldung)")
                                              .format(rank, label))
            tile.sign_button.update_property([Gtk.AccessibleProperty.LABEL], [f"{rank}. {label}"])

    # --- Signs --------------------------------------------------------------------------

    def rank(self, device):
        """The place of DEVICE's sign in the order of the room, or None."""
        if not device.sign or device.connection != "connected":
            return None
        raised = sorted((d.sign_at, gc.seat_key(d.seat)) for d in self.room_devices()
                        if d.sign and d.connection == "connected")
        return raised.index((device.sign_at, gc.seat_key(device.seat))) + 1

    def clear_signs(self, devices):
        for device in devices:
            if device.sign:
                self.send(device, {"cmd": "clear-sign"})

    def update_all(self):
        for device in self.room_devices():
            if device.tile:
                device.tile.update()

    # --- Messages of the devices --------------------------------------------------------

    def on_connected(self, device):
        device.fresh = True
        device.connected_at = now()

    def insist(self, device):
        """What somebody has switched on wins over what a colleague has
        switched off, both while the device was away, whoever's app connects
        first: put back once if it disappears soon after the connection."""
        insisting = self.insisting.get(device.name, set())
        if now() - device.connected_at > INSIST_SECONDS:
            insisting.clear()
        for key in [key for key in insisting if not getattr(device, key)]:
            self.switch(device, key, True)

    def on_state(self, device, header):
        """A device's state: its blocks, its sign; puts a block back that the
        room's switch wants but the device has not (it was restarted, or
        joined the room), and lifts what was switched off here while it was
        away. Nothing else is lifted: a colleague may have switched it on."""
        old_sign = device.sign
        restricted = bool(kiosk_app.in_force(device))
        first = device.fresh   # the first state after connecting
        for key in BLOCK_KEYS:
            setattr(device, key, bool(header.get(key)))
        device.kiosk = gc.kiosk_packages(header.get("kiosk"))
        device.kiosk_apps = gc.kiosk_apps(header.get("kiosk_apps"))
        device.kiosk_addresses = gc.kiosk_addresses(header.get("kiosk_addresses"))
        device.kiosk_set, device.kiosk_home = gc.kiosk_name(header.get("kiosk_set")), header.get("kiosk_home") is True
        device.kiosk_offers = gc.kiosk_offers(header.get("kiosk_offers"))
        self.note_kiosk(device, restricted, first)
        before, device.incomplete = device.incomplete, gc.incomplete(header.get("incomplete"))
        if set(device.incomplete) - set(before):
            # During an exam the teacher does not look at every tile.
            self.toast(tr("{}: not completely blocked, {}", "{}: nicht vollständig gesperrt, {}").format(device.name, kiosk_app.gaps(device)),
                       notify=True, tag=f"gap-{device.name}")
        elif before and not device.incomplete:
            self.window.withdraw(f"gap-{device.name}")
        sign = header.get("sign") if header.get("sign") in signs.NAMES else ""
        if sign and not old_sign:
            age = header.get("sign_age", 0)
            device.sign_at = time.monotonic() - (age if isinstance(age, (int, float)) and age >= 0 else 0)
        device.sign = sign
        closed = header.get("webfilter_closed", 0)
        if isinstance(closed, int) and closed > device.webfilter_closed and not first:
            self.toast(tr("{}: Firefox ran without the web filter and was closed",
                          "{}: Firefox lief ohne Webfilter und wurde geschlossen").format(device.name),
                       notify=True, tag=f"webfilter-{device.name}")
        device.webfilter_closed = closed if isinstance(closed, int) else 0
        lifting = self.lifting.setdefault(device.name, set())
        lifting.intersection_update([key for key in lifting if getattr(device, key)])
        if not kiosk_app.in_force(device):
            self.ending.discard(device.name)
        if device.fresh:
            device.fresh = False
            again = []
            for key, words in REAPPLY:
                has = bool(getattr(device, key))
                if not self.offers(device, key):
                    continue
                if self.effective(device, key) and not has:
                    self.send(device, self.command(key, True))
                    again.append(t(words))
                elif has and key in lifting:
                    self.send(device, self.command(key, False))
                elif has and device.want.get(key) is None and not self.room_flags()[key]:
                    # Locked or blocked before this app saw it (the app was
                    # started again): it stays so after a restart, too.
                    device.want[key] = True
            if device.name in self.ending:
                self.send(device, {"cmd": "kiosk", "packages": []})
            if self.restore_kiosk(device):
                again.append(tr("apps restricted again", "Apps wieder eingeschränkt"))
            if again:
                # A device back after an outage, locked and blocked again:
                # always a desktop notification, also with the window in front.
                self.toast(f"{device.name}: " + ", ".join(again), notify="always", tag=f"device-{device.name}")
        if not first:
            self.insist(device)
        if sign and sign != old_sign and not first:
            label = signs.label(sign, tr)
            self.toast(tr("Seat {}: {}", "Platz {}: {}").format(device.seat or device.name, label),
                       notify=True, tag=f"sign-{device.name}")
        elif old_sign and not sign:
            self.window.withdraw(f"sign-{device.name}")
        if sign != old_sign:
            self.update_all()

    def adopt(self):
        """When the app starts (or the room is changed), the switches show
        what the devices have: on if every connected device has the block."""
        room = self.window.room
        if room in self.touched:
            return
        connected = [d for d in self.room_devices() if d.connection == "connected"]
        flags = self.room_flags()
        for key, _toast in REAPPLY:
            able = [d for d in connected if self.offers(d, key)]
            flags[key] = bool(able) and all(getattr(d, key) for d in able)
        self.sync_switches()

    def on_message(self, header):
        """Messages of the helper that are not about one tile; True if handled."""
        kind = header.get("type")
        if kind == "known":
            self.known = {d["name"]: d for d in header.get("devices", []) if isinstance(d, dict) and "name" in d}
            self.add_absent()
            return True
        if kind == "webfilter":
            self.webfilter = webfilter.clean(header.get("settings")) or self.webfilter
            self.window.sidebar.refresh_soon()
            return True
        if kind == "woken":
            return True
        if kind == "power":
            return True
        return False

    def add_absent(self):
        """Tiles for the devices of the room the helper knows but that are
        not in the network now: they can be switched on."""
        window = self.window
        added = False
        for name, entry in self.known.items():
            if entry.get("room") != window.room or name in window.devices or name == window.own_name:
                continue
            device = window.new_device(name, entry.get("seat", ""))
            device.connection = "gone"
            device.tile.update()
            added = True
        if added:
            window.show_tiles()
        self.update_all()

    # --- Power --------------------------------------------------------------------------

    def wake(self, devices):
        names = [d.name for d in devices if self.can_wake(d)]
        link = self.window.link
        if not names or not link:
            return
        for name in names:
            link.send({"cmd": "wake", "name": name})
        if len(names) == 1:
            self.toast(tr("Switching on {}", "{} wird eingeschaltet").format(names[0]))
        else:
            self.toast(tr("Switching on {} devices", "{} Geräte werden eingeschaltet").format(len(names)))

    def power(self, devices, action, everyone):
        targets = [d for d in devices if d.connection == "connected" and d.offers(action)]
        if not targets:
            return
        off = action == "poweroff"
        if everyone:
            heading = tr("Switch off all devices?", "Alle Geräte ausschalten?") if off else \
                tr("Restart all devices?", "Alle Geräte neu starten?")
            body = tr("{} devices of room {} are switched off at once. Unsaved work is lost.",
                      "{} Geräte in Raum {} werden sofort ausgeschaltet. Nicht gespeicherte Arbeit geht verloren.") \
                if off else tr("{} devices of room {} restart at once. Unsaved work is lost.",
                               "{} Geräte in Raum {} werden sofort neu gestartet. Nicht gespeicherte Arbeit geht "
                               "verloren.")
            body = body.format(len(targets), self.window.room)
        else:
            heading = tr("Switch off {}?", "{} ausschalten?") if off else tr("Restart {}?", "{} neu starten?")
            heading = heading.format(targets[0].name)
            body = tr("The device is switched off at once. Unsaved work is lost.",
                      "Das Gerät wird sofort ausgeschaltet. Nicht gespeicherte Arbeit geht verloren.") if off else \
                tr("The device restarts at once. Unsaved work is lost.",
                   "Das Gerät wird sofort neu gestartet. Nicht gespeicherte Arbeit geht verloren.")
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("cancel", tr("Cancel", "Abbrechen"))
        dialog.add_response(action, tr("Switch off", "Ausschalten") if off else tr("Restart", "Neu starten"))
        dialog.set_response_appearance(action, Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def on_response(_dialog, response):
            if response != action:
                return
            sent = [d for d in targets if self.send(d, {"cmd": "power", "action": action})]
            if len(sent) == 1:
                self.toast((tr("Switching off {}", "{} wird ausgeschaltet") if off else
                                   tr("Restarting {}", "{} wird neu gestartet")).format(sent[0].name))
            elif sent:
                self.toast((tr("Switching off {} devices", "{} Geräte werden ausgeschaltet") if off else
                                   tr("Restarting {} devices", "{} Geräte werden neu gestartet")).format(len(sent)))

        dialog.connect("response", on_response)
        self.dialog = dialog
        dialog.present(self.window)

    # --- Only tablets: reset without a restart, restrict the apps ------------------------------------------

    def sync_android(self):
        """The entries for all devices that only tablets have are there
        while the room has one."""
        android = any(d.offers(name) for d in self.room_devices() for name in gc.ANDROID_FEATURES)
        if android == self.android:
            return
        self.android = android
        self.tablets_menu.remove_all()
        if android:
            for label, action in TABLET_ENTRIES:
                self.tablets_menu.append(t(label), f"win.{action}")
        self.window.sidebar.refresh_soon()

    def reset(self, devices, everyone):
        """Resets tablets as at their start, after a question."""
        targets = [d for d in devices if d.connection == "connected" and d.offers("reset")]
        if not targets:
            return
        body = tr("Files, the browser's data and the apps' data on it are deleted.",
                  "Dateien, Browser- und App-Daten darauf werden gelöscht.")
        if everyone:
            heading = tr("Reset all tablets?", "Alle Tablets zurücksetzen?")
            body = tr("{} tablets of room {}: files, the browser's data and the apps' data are deleted.",
                      "{} Tablets in Raum {}: Dateien, Browser- und App-Daten werden gelöscht.").format(
                          len(targets), self.window.room)
        else:
            heading = tr("Reset {}?", "{} zurücksetzen?").format(targets[0].name)
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("cancel", tr("Cancel", "Abbrechen"))
        dialog.add_response("reset", tr("Reset", "Zurücksetzen"))
        dialog.set_response_appearance("reset", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def on_response(_dialog, response):
            sent = [d for d in targets if response == "reset" and self.send(d, {"cmd": "reset"})]
            if len(sent) == 1:
                self.toast(tr("Resetting {}", "{} wird zurückgesetzt").format(sent[0].name))
            elif sent:
                self.toast(tr("Resetting {} tablets", "{} Tablets werden zurückgesetzt").format(len(sent)))

        dialog.connect("response", on_response)
        self.dialog = dialog
        dialog.present(self.window)

    def open_kiosk(self, devices, everyone=False):
        """What stays, and for how long."""
        targets = [d for d in devices if d.connection == "connected" and d.offers("kiosk")]
        if targets:
            self.kiosk_dialog = kiosk_app.Dialog(targets, lambda *chosen: self.kiosk(*chosen, everyone), self.kiosk_icons)
            self.kiosk_dialog.present(self.window)
            self.ask_icons(targets)

    def ask_icons(self, devices):
        """The icons this app does not know yet, each from one tablet that has it."""
        asked = set(self.kiosk_icons)
        for device in devices:
            if not device.kiosk_offers["icons"]:
                continue
            wanted = {"packages": [key for key in device.kiosk_apps if key not in asked],
                      "addresses": [key for key in device.kiosk_offers["pages"] if key not in asked]}
            asked.update(*wanted.values())
            if any(wanted.values()):
                self.send(device, {"cmd": "kiosk-icons", **wanted})

    def on_icon(self, header, payload):
        icon = gc.kiosk_icon(header, payload)
        # Only what the tablets offer; a tablet cannot fill the memory with others.
        if icon and len(self.kiosk_icons) < MAX_ICONS and any(icon[0] in d.kiosk_apps or icon[0] in d.kiosk_offers["pages"] for d in self.window.devices.values()):
            texture = self.kiosk_icons[icon[0]] = kiosk_app.icon_texture(icon[1])
            if self.kiosk_dialog:
                self.kiosk_dialog.add_icon(icon[0], texture)

    @staticmethod
    def kiosk_for(device, what):
        """What of WHAT the device offers, as keys of the command; None: nothing."""
        if what.get("home"):
            return what if device.kiosk_offers["home"] else None
        if "set" in what:
            return what if what["set"] in device.kiosk_offers["sets"] else None
        own = {"packages": [package for package in what["packages"] if package in device.kiosk_apps]}
        addresses = [address for address in what["addresses"] if address in device.kiosk_offers["pages"]]
        if addresses:
            own["addresses"] = addresses
        return own if own["packages"] or addresses else None

    def note_kiosk(self, device, before, first):
        """Lifted on the device, or by a colleague: then this app must not
        put it back after a restart."""
        if kiosk_app.in_force(device):
            wish = self.room_kiosk.get(self.window.room)
            if device.want_kiosk is None and wish:
                device.want_kiosk = KioskWish(wish.what, wish.until)
            elif device.want_kiosk is None:
                # From before this app saw it. How long it still lasts, the device does not say.
                what = {"home": True} if device.kiosk_home else {"set": device.kiosk_set} if device.kiosk_set else \
                    {"packages": device.kiosk, "addresses": device.kiosk_addresses}
                device.want_kiosk = KioskWish(what, now() + kiosk_app.DEFAULT * 60)
            device.want_kiosk.confirmed = True
        elif before and not first and device.want_kiosk and device.want_kiosk.confirmed:
            device.want_kiosk = KioskWish(None, 0)

    def restore_kiosk(self, device):
        """After a restart, or for a device that comes later: the restriction
        for the time that is left. True if it was sent."""
        wish = device.want_kiosk or self.room_kiosk.get(self.window.room)
        minutes = int((wish.until - now()) // 60) if wish else 0
        if minutes < 1 or not wish.what or kiosk_app.in_force(device):
            return False
        own = self.kiosk_for(device, wish.what)
        return bool(own) and self.send(device, {"cmd": "kiosk", **own, "minutes": minutes})

    def kiosk(self, devices, what, minutes, everyone=False):
        """Leaves only WHAT (kiosk_app.Dialog) on DEVICES for MINUTES; None
        ends it. EVERYONE: the whole room, also a device that comes later."""
        until = now() + minutes * 60
        if everyone:
            self.room_kiosk[self.window.room] = KioskWish(what, until)
        for device in devices:
            device.want_kiosk = KioskWish(what, until)
        if what is None:
            for device in devices:
                self.ending.add(device.name)
                if kiosk_app.in_force(device):
                    self.send(device, {"cmd": "kiosk", "packages": []})
            return
        for device in devices:
            self.ending.discard(device.name)
            own = self.kiosk_for(device, what)
            if own:
                self.send(device, {"cmd": "kiosk", **own, "minutes": minutes})
        # Nobody may believe that a tablet is restricted which is not.
        GLib.timeout_add_seconds(KIOSK_SECONDS, self.check_kiosk, devices)

    def check_kiosk(self, devices):
        free = [d.name for d in devices if d.connection == "connected" and not kiosk_app.in_force(d)]
        if free:
            self.toast(tr("Not restricted, none of these apps there: {}", "Nicht eingeschränkt, keine dieser Apps vorhanden: {}")
                       .format(", ".join(free)))
        return GLib.SOURCE_REMOVE

    # --- TEST ONLY -----------------------------------------------------------------------

    def test_state(self, device):
        return {**{key: getattr(device, key) for key in BLOCK_KEYS}, "sign": device.sign,
                "platform": device.platform, "features": sorted(device.features), "kiosk": device.kiosk,
                "restricted": kiosk_app.in_force(device), "sign_order": self.rank(device), "can_wake": self.can_wake(device)}

    def test_room(self):
        flags = self.room_flags()
        return {**{f"switch_{key}": flags[key] for key in BLOCK_KEYS},
                "switch_locked": flags["locked"], "webfilter_settings": self.webfilter, "known": sorted(self.known), "toasts": self.toasts[-10:],
                "notifications": self.window.notifications[-10:]}


def simulated_state(device):
    """TEST ONLY (--simulate): blocks and signs of the made-up devices."""
    raised = {"02": ("question", 50), "04": ("done", 30), "09": ("thumbs-up", 12), "11": ("slower", 4)}
    sign, age = raised.get(device.seat, ("", 0))
    tablet = {}
    if os.environ.get("GOLDFISH_CLASSROOM_TEST_TABLET") == device.seat:
        # One of them is a tablet with Android.
        tablet = {"platform": "android", "features": [f for f in gc.FEATURES if f not in ("poweroff", "wake")]
                  + list(gc.ANDROID_FEATURES),
                  "kiosk_apps": [{"package": "org.example.maths", "name": "Mathe"},
                                 {"package": "org.example.text", "name": "Textverarbeitung"}],
                  "kiosk_offers": {"home": True, "sets": ["Klassenarbeit", "Leer"],
                                   "icons": True, "pages": [{"address": "https://anton.example", "name": "ANTON"}]}}
    return {**tablet, "internet": True, "drives": device.seat in ("01", "02", "03", "04"),
            "localsend": device.seat in ("01", "02"), "webfilter": device.seat in ("05", "08", "10"),
            "storage": device.seat in ("02", "03", "07"), "media": device.seat in ("03", "08"),
            "sign": sign, "sign_age": age, "user": {"01": "anna.k", "04": "ben.m", "10": "lea.s"}.get(device.seat, "")}


def simulated_command(link, device, message):
    """TEST ONLY (--simulate): what a made-up device answers."""
    state = {"type": "state", "name": device.name, "locked": device.locked, "picture": device.picture,
             **{key: getattr(device, key) for key in BLOCK_KEYS}, "sign": device.sign, "user": device.user,
             "sign_age": round(time.monotonic() - device.sign_at, 1) if device.sign else 0,
             "platform": device.platform, "features": sorted(device.features), "kiosk": device.kiosk,
             "kiosk_apps": [{"package": package, "name": name} for package, name in device.kiosk_apps.items()],
             "kiosk_addresses": device.kiosk_addresses, "kiosk_set": device.kiosk_set, "kiosk_home": device.kiosk_home,
             "kiosk_offers": {**device.kiosk_offers, "pages": [
                 {"address": address, "name": name} for address, name in device.kiosk_offers["pages"].items()]}}
    cmd = message.get("cmd")
    if cmd in ("lock", "unlock"):
        state["locked"] = cmd == "lock"
    elif cmd in BLOCK_KEYS:
        state[cmd] = bool(message.get("on"))
    elif cmd == "clear-sign":
        state["sign"] = ""
    elif cmd == "kiosk-icons":
        # The first app has none.
        for kind, key in [("package", p) for p in message["packages"][1:]] + [("address", a) for a in message["addresses"]]:
            link.on_message({"type": "icon", "name": device.name, kind: key}, bytes((245, 130, 31, 255)) * gc.ICON_SIZE ** 2)
        return
    elif cmd == "kiosk":
        apps = message.get("packages", ["org.example.maths"])
        if message.get("set") == "Leer":   # a list of which nothing is installed
            apps = []
        state.update(kiosk=apps, kiosk_addresses=message.get("addresses", []), kiosk_home=message.get("home", False),
                     kiosk_set=message.get("set", "") if apps else "")
    elif cmd == "power":
        link.on_message({"type": "closed", "name": device.name, "reason": ""}, None)
        return
    else:
        return
    link.on_message(state, None)
