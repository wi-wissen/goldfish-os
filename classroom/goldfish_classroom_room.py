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
- Signs ("Melden"): a badge at the top right of the picture with the place
  in the order ("1.", "2." …) and the sign's icon; a click on it takes it
  away.
"""

import sys
import time

from gi.repository import Adw, Gio, GLib, Gtk

sys.path.insert(0, "/usr/lib/goldfish")
import goldfish_classroom as gc  # noqa: E402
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


def t(pair):
    return tr(*pair)


class RoomControls:
    def __init__(self, window):
        self.window = window
        self.flags = {}          # room -> {"locked": bool, block key: bool}: the switches
        self.touched = set()     # rooms whose switches were used (no adopting any more)
        self.known = {}          # name -> {"room", "seat"}: devices the helper has seen
        self.updating = False
        self.webfilter = webfilter.clean(webfilter.DEFAULT)   # its settings, from the helper
        self.toasts = []         # the messages shown (for the test hook)
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(window.get_display(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        for name, callback in (("wake-all", lambda *_: self.wake(self.room_devices())),
                               ("reboot-all", lambda *_: self.power(self.room_devices(), "reboot", True)),
                               ("poweroff-all", lambda *_: self.power(self.room_devices(), "poweroff", True)),
                               ("clear-signs", lambda *_: self.clear_signs(self.room_devices()))):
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

    def send(self, device, message):
        link = self.window.link
        if link and device.connection == "connected":
            link.command(device, message)
            return True
        return False

    def can_wake(self, device):
        return device.name in self.known and device.connection != "connected"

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
        self.window.sidebar.refresh_soon()

    def count(self, key):
        """For the pane "Alle Geräte": (devices with KEY in force, devices)
        among the connected devices of the room, or None while all of them
        agree with the room's switch (or none is connected). A device's own
        state counts, as it last said it (a switch just used shows the count
        until the devices have answered)."""
        connected = [d for d in self.room_devices() if d.connection == "connected"]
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
            self.send(device, self.command(key, on))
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
            self.send(device, self.command("locked", locked))

    # --- Tiles --------------------------------------------------------------------------

    @staticmethod
    def add_device_sections(menu):
        """The sections for one device (actions "tile.*"): blocks, showing
        the screen, sign, power."""
        blocks = Gio.Menu()
        for key, _icon, label, *_rest in BLOCKS:
            blocks.append(t(label), f"tile.{key}")
        menu.append_section(None, blocks)
        menu.append_section(None, show_app.section("tile"))
        rest = Gio.Menu()
        rest.append(tr("Remove sign", "Meldung entfernen"), "tile.clear-sign")
        menu.append_section(None, rest)
        power = Gio.Menu()
        power.append(tr("Switch on", "Einschalten"), "tile.wake")
        power.append(tr("Restart", "Neu starten"), "tile.reboot")
        power.append(tr("Switch off", "Ausschalten"), "tile.poweroff")
        menu.append_section(None, power)
        return menu

    def device_menu(self):
        """The menu of the large view: the device's actions besides looking
        and locking (the page has the tile's action group)."""
        return self.add_device_sections(Gio.Menu())

    def extend_tile(self, tile, menu, overlay, caption):
        device = tile.device
        for key, *_rest in BLOCKS:
            action = Gio.SimpleAction.new_stateful(key, None, GLib.Variant("b", False))
            action.connect("change-state", self.on_tile_block, device, key)
            tile.actions.add_action(action)
        self.add_device_sections(menu)
        self.window.shows.extend_tile(tile, caption)
        for name, callback in (("wake", lambda *_: self.wake([device])),
                               ("reboot", lambda *_: self.power([device], "reboot", False)),
                               ("poweroff", lambda *_: self.power([device], "poweroff", False)),
                               ("clear-sign", lambda *_: self.clear_signs([device]))):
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

    def on_tile_block(self, action, value, device, key):
        on = value.get_boolean()
        action.set_state(value)
        device.want[key] = on
        self.send(device, self.command(key, on))

    def update_tile(self, tile):
        device = tile.device
        connected = device.connection == "connected"
        for key, *_rest in BLOCKS:
            action = tile.actions.lookup_action(key)
            action.set_state(GLib.Variant("b", bool(getattr(device, key)) and connected))
            action.set_enabled(connected)
            tile.block_marks[key].set_visible(bool(getattr(device, key)) and connected)
        for name in ("reboot", "poweroff"):
            tile.actions.lookup_action(name).set_enabled(connected)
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

    def on_state(self, device, header):
        """A device's state: its blocks, its sign; puts a block back that the
        room's switch wants but the device has not (it was restarted, or
        joined the room)."""
        old_sign = device.sign
        first = device.fresh   # the first state after connecting
        for key in BLOCK_KEYS:
            setattr(device, key, bool(header.get(key)))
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
        if device.fresh:
            device.fresh = False
            again = []
            for key, words in REAPPLY:
                has = bool(getattr(device, key))
                if self.effective(device, key) and not has:
                    self.send(device, self.command(key, True))
                    again.append(t(words))
                elif has and device.want.get(key) is None and not self.room_flags()[key]:
                    # Locked or blocked before this app saw it (the app was
                    # started again): it stays so after a restart, too.
                    device.want[key] = True
            if again:
                # A device back after an outage, locked and blocked again:
                # always a desktop notification, also with the window in front.
                self.toast(f"{device.name}: " + ", ".join(again), notify="always", tag=f"device-{device.name}")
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
            flags[key] = bool(connected) and all(getattr(d, key) for d in connected)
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
        targets = [d for d in devices if d.connection == "connected"]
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

    # --- TEST ONLY -----------------------------------------------------------------------

    def test_state(self, device):
        return {**{key: getattr(device, key) for key in BLOCK_KEYS}, "sign": device.sign,
                "sign_order": self.rank(device), "can_wake": self.can_wake(device)}

    def test_room(self):
        flags = self.room_flags()
        return {**{f"switch_{key}": flags[key] for key in BLOCK_KEYS},
                "switch_locked": flags["locked"], "webfilter_settings": self.webfilter, "known": sorted(self.known), "toasts": self.toasts[-10:],
                "notifications": self.window.notifications[-10:]}


def simulated_state(device):
    """TEST ONLY (--simulate): blocks and signs of the made-up devices."""
    raised = {"02": ("question", 50), "04": ("done", 30), "09": ("thumbs-up", 12), "11": ("slower", 4)}
    sign, age = raised.get(device.seat, ("", 0))
    return {"internet": True, "drives": device.seat in ("01", "02", "03", "04"),
            "localsend": device.seat in ("01", "02"), "webfilter": device.seat in ("05", "08", "10"),
            "storage": device.seat in ("02", "03", "07"), "media": device.seat in ("03", "08"),
            "sign": sign, "sign_age": age, "user": {"01": "anna.k", "04": "ben.m", "10": "lea.s"}.get(device.seat, "")}


def simulated_command(link, device, message):
    """TEST ONLY (--simulate): what a made-up device answers."""
    state = {"type": "state", "name": device.name, "locked": device.locked, "picture": device.picture,
             **{key: getattr(device, key) for key in BLOCK_KEYS}, "sign": device.sign, "user": device.user,
             "sign_age": round(time.monotonic() - device.sign_at, 1) if device.sign else 0}
    cmd = message.get("cmd")
    if cmd in ("lock", "unlock"):
        state["locked"] = cmd == "lock"
    elif cmd in BLOCK_KEYS:
        state[cmd] = bool(message.get("on"))
    elif cmd == "clear-sign":
        state["sign"] = ""
    elif cmd == "power":
        link.on_message({"type": "closed", "name": device.name, "reason": ""}, None)
        return
    else:
        return
    link.on_message(state, None)
