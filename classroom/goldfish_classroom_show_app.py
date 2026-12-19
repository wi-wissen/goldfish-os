"""The app Klassenraum (goldfish-classroom): "Bildschirm zeigen", the
teacher's own screen on the devices of the room. Used by the window
(ClassroomWindow, attribute "shows").

Header bar, "Geräte", for all devices: Bildschirm zeigen (full screen: the
devices show nothing else and take no input, as when locked), Im Fenster
zeigen (a window the pupil can move, shrink or close), and while it is
shown Zeigen beenden instead. The tile's menu and the large view's menu
have the same for one device. While the screen is shown to any device a
banner says so, with the button Beenden; a tile whose device shows it has
a mark.

How: the app starts goldfish-classroom-capture --show in its own session
(the sending side, goldfish_classroom_show.py), tells each device the mode
over its connection ({"cmd": "show", "mode": ...}) and asks the root helper
for the device's picture connection ({"cmd": "show", "name": ...}). In full
screen a picture connection that ended is opened again while the showing
goes on (the pupil cannot leave it); in a window its end means the pupil
closed the window, and the showing is over for that device. A device that
joins the room, or comes back, while the screen is shown to all gets it
too. When the showing starts, the window minimises itself first, and the
sending side starts only after that (MINIMISE_MS), so no picture with the
tiles of the classmates goes out. On the teacher PC the GNOME Shell
extension (classroom/extension/teacher.js) then shows the orange
"Bildschirm wird gezeigt" in the taskbar, with Zeigen beenden as the only
entry of its menu; it reads the application's exported actions
"showing" (state: true while the screen is shown) and "show-end". The
showing ends with Beenden, with the app's window, and when the
root helper ends (the permission is gone): the sending side is stopped, and
each device ends its part when its connection closes.
"""

import os
import socket
import subprocess
import sys

from gi.repository import Adw, Gio, GLib, Gtk

sys.path.insert(0, "/usr/lib/goldfish")
import goldfish_classroom as gc  # noqa: E402
from goldfish_common import tr  # noqa: E402

CAPTURE = gc.LIBEXEC + "/goldfish-classroom-capture"
RETRY_SECONDS = 2
# After the window was told to minimise: the time before the sending side
# starts (GNOME Shell's minimise animation takes a quarter of a second).
MINIMISE_MS = 1000
FULLSCREEN, WINDOW = gc.SHOW_MODES
ITEMS = ((FULLSCREEN, ("Show screen", "Bildschirm zeigen")),
         (WINDOW, ("Show in a window", "Im Fenster zeigen")),
         ("end", ("Stop showing", "Zeigen beenden")))


def section(scope):
    """The menu section, for the actions of SCOPE ("win": all devices,
    "tile": one). An item is in the menu only while it can be used."""
    menu = Gio.Menu()
    for name, label in ITEMS:
        item = Gio.MenuItem.new(tr(*label), f"{scope}.show-{name}")
        item.set_attribute_value("hidden-when", GLib.Variant("s", "action-disabled"))
        menu.append_item(item)
    return menu


SESSION_MANAGER = "org.gnome.SessionManager"
INHIBIT_IDLE = 8    # org.gnome.SessionManager.Inhibit: the session does not become idle


class ShowControls:
    def __init__(self, window):
        self.window = window
        self.room_mode = None       # the mode shown to all devices of the room
        self.sender = None          # the sending side: {"process", "sock", "reader", "watch"}
        self.listening = False      # it accepts the devices' connections
        self.viewers = 0            # devices that get the picture now
        self.restart_id = 0
        self.inhibited = 0          # the cookie of the idle inhibitor while showing
        self.banners = []
        self.actions = {}
        self.hold_id = 0            # waiting for the window to be minimised
        # For the Shell extension on the teacher PC (teacher.js): exported on
        # the session bus with the application's other actions.
        app = window.get_application()
        self.showing = Gio.SimpleAction.new_stateful("showing", None, GLib.Variant("b", False))
        self.showing.set_enabled(False)     # the extension can read it, not change it
        app.add_action(self.showing)
        end = Gio.SimpleAction(name="show-end")
        end.connect("activate", lambda *_: self.stop(self.devices(), True))
        app.add_action(end)
        for name, callback in ((FULLSCREEN, lambda *_: self.start(self.devices(), FULLSCREEN, True)),
                               (WINDOW, lambda *_: self.start(self.devices(), WINDOW, True)),
                               ("end", lambda *_: self.stop(self.devices(), True))):
            action = Gio.SimpleAction(name=f"show-{name}")
            action.connect("activate", callback)
            window.add_action(action)
            self.actions[name] = action
        self.update()

    def devices(self):
        return list(self.window.devices.values())

    def active(self):
        return any(device.show for device in self.devices())

    # --- The window's parts ---------------------------------------------------------------

    def banner(self):
        banner = Adw.Banner(title=tr("The screen is shown", "Bildschirm wird gezeigt"),
                            button_label=tr("Stop", "Beenden"), revealed=self.active())
        banner.connect("button-clicked", lambda _b: self.stop(self.devices(), True))
        self.banners.append(banner)
        return banner

    def extend_tile(self, tile, caption):
        device = tile.device
        for name, callback in ((FULLSCREEN, lambda *_: self.start([device], FULLSCREEN)),
                               (WINDOW, lambda *_: self.start([device], WINDOW)),
                               ("end", lambda *_: self.stop([device]))):
            action = Gio.SimpleAction(name=f"show-{name}")
            action.connect("activate", callback)
            tile.actions.add_action(action)
        tile.show_mark = Gtk.Image(icon_name="screen-shared-symbolic", visible=False,
                                   tooltip_text=tr("The screen is shown", "Bildschirm wird gezeigt"))
        caption.insert_child_after(tile.show_mark, tile.lock_icon)

    def update_tile(self, tile):
        device = tile.device
        connected = device.connection == "connected"
        for mode in gc.SHOW_MODES:
            tile.actions.lookup_action(f"show-{mode}").set_enabled(connected and not device.show)
        tile.actions.lookup_action("show-end").set_enabled(bool(device.show))
        tile.show_mark.set_visible(connected and bool(device.shown))

    def update(self):
        active = self.active()
        usable = bool(self.window.link) and self.window.ready
        for mode in gc.SHOW_MODES:
            self.actions[mode].set_enabled(usable and not active)
        self.actions["end"].set_enabled(active)
        if self.showing.get_state().get_boolean() != active:
            self.showing.set_state(GLib.Variant("b", active))
        self.banners = [banner for banner in self.banners if banner.get_root() is not None or banner is self.banners[0]]
        for banner in self.banners:
            banner.set_revealed(active)
        for device in self.devices():
            if device.tile:
                device.tile.update()

    # --- Starting and ending ---------------------------------------------------------------

    def start(self, devices, mode, everyone=False):
        if everyone:
            self.room_mode = mode
        for device in devices:
            if device.connection == "connected" or everyone:
                device.show, device.show_sent = mode, None
        if not self.sender and not self.hold_id and self.active():
            # Out of the way before anything is sent: the pupils must not see the tiles.
            self.window.minimize()
            self.hold_id = GLib.timeout_add(MINIMISE_MS, self.on_minimised)
        self.apply()
        self.update()

    def stop(self, devices, everyone=False):
        link = self.window.link
        if everyone:
            self.room_mode = None
        for device in devices:
            if device.show and link and device.connection == "connected":
                link.command(device, {"cmd": gc.SHOW, "mode": "off"})
                link.send({"cmd": "endshow", "name": device.name})
            device.show = device.show_sent = None
        if not self.active():
            self.room_mode = None
            if self.hold_id:
                GLib.source_remove(self.hold_id)
                self.hold_id = 0
            self.stop_sender()
        self.update()

    def on_minimised(self):
        self.hold_id = 0
        self.apply()
        return False

    def apply(self):
        """Tells every device that should show the screen and does not yet."""
        if self.hold_id:
            return False
        link = self.window.link
        wanted = [d for d in self.devices() if d.show and d.connection == "connected" and d.show_sent != d.show]
        if not wanted or not link:
            return False
        if not self.listening:
            self.start_sender()
            return False
        for device in wanted:
            link.command(device, {"cmd": gc.SHOW, "mode": device.show})
            link.send({"cmd": "show", "name": device.name})
            device.show_sent = device.show
        return False

    # --- The sending side -------------------------------------------------------------------

    def start_sender(self):
        if self.sender or self.restart_id:
            return
        ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            process = subprocess.Popen([CAPTURE, "--show"], stdin=subprocess.DEVNULL, pass_fds=(theirs.fileno(),),
                                       env={**os.environ, "GOLDFISH_CLASSROOM_FD": str(theirs.fileno())})
        except OSError as error:
            print(f"show: {error}", file=sys.stderr)
            ours.close()
            theirs.close()
            return
        theirs.close()
        ours.setblocking(False)
        watch = GLib.io_add_watch(ours.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR,
                                  self.on_sender_data)
        self.sender = {"process": process, "sock": ours, "reader": gc.Reader(), "watch": watch}
        self.keep_awake(True)

    def keep_awake(self, on):
        """The teacher talks and touches nothing: the screen must not go
        dark meanwhile (a dark screen sends no pictures). An idle inhibitor
        of the session manager, held while the sending side runs; it also
        goes when the app ends."""
        if on == bool(self.inhibited):
            return
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            if on:
                reply = bus.call_sync(
                    SESSION_MANAGER, "/org/gnome/SessionManager", SESSION_MANAGER, "Inhibit",
                    GLib.Variant("(susu)", ("io.github.wi_wissen.GoldfishOS.Classroom", 0,
                                            tr("The screen is shown", "Bildschirm wird gezeigt"), INHIBIT_IDLE)),
                    GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 2000, None)
                self.inhibited = reply.unpack()[0]
            else:
                cookie, self.inhibited = self.inhibited, 0
                bus.call_sync(SESSION_MANAGER, "/org/gnome/SessionManager", SESSION_MANAGER, "Uninhibit",
                              GLib.Variant("(u)", (cookie,)), None, Gio.DBusCallFlags.NONE, 2000, None)
        except GLib.Error as error:
            print(f"show: the screen may go dark: {error.message}", file=sys.stderr)

    def on_sender_data(self, _fd, _condition):
        sender = self.sender
        try:
            data = sender["sock"].recv(65536)
            messages = sender["reader"].feed(data) if data else None
        except BlockingIOError:
            return True
        except (OSError, gc.ProtocolError):
            messages = None
        if messages is None:
            # It ended by itself: again soon, while the screen is still shown.
            sender["watch"] = 0
            self.stop_sender()
            if self.active():
                self.restart_id = GLib.timeout_add_seconds(RETRY_SECONDS, self.restart_sender)
            return False
        for header, _payload in messages:
            if header.get("type") == "views" and isinstance(header.get("count"), int):
                self.viewers = header["count"]
                if not self.listening:
                    self.listening = True
                    self.apply()
        return True

    def restart_sender(self):
        self.restart_id = 0
        for device in self.devices():
            device.show_sent = None
        self.apply()
        return False

    def stop_sender(self):
        sender, self.sender = self.sender, None
        self.listening, self.viewers = False, 0
        self.keep_awake(False)
        if self.restart_id:
            GLib.source_remove(self.restart_id)
            self.restart_id = 0
        if sender:
            if sender["watch"]:
                GLib.source_remove(sender["watch"])
            sender["sock"].close()      # it ends on EOF
            sender["process"].terminate()
            sender["process"].wait()

    # --- What the devices and the helper say ---------------------------------------------

    def on_message(self, header):
        """True if HEADER was the helper's message about a picture connection."""
        if header.get("type") != "showclosed":
            return False
        device = self.window.devices.get(header.get("name"))
        if device and device.show_sent:
            if device.show == WINDOW:
                # The pupil closed the window.
                self.stop([device])
            else:
                device.show_sent = None
                GLib.timeout_add_seconds(RETRY_SECONDS, self.apply)
        return True

    def on_state(self, device, header):
        device.shown = header.get("shown") if header.get("shown") in gc.SHOW_MODES else ""

    def on_connected(self, device):
        """A device joined the room or came back."""
        device.show_sent = None
        if self.room_mode and not device.show:
            device.show = self.room_mode
        if device.show:
            self.apply()
            self.update()

    def on_closed(self, device):
        device.show_sent, device.shown = None, ""

    def on_link_end(self):
        """The root helper ended (the app closes, or the permission is
        gone): nothing is shown any more."""
        self.room_mode = None
        for device in self.devices():
            device.show = device.show_sent = None
            device.shown = ""
        self.stop_sender()
        self.update()

    # --- TEST ONLY ------------------------------------------------------------------------

    def test_command(self, words):
        """TEST ONLY: "show fullscreen|window|end [NAME]"."""
        if words[:1] != ["show"] or len(words) not in (2, 3) or words[1] not in gc.SHOW_MODES + ("end",):
            return False
        device = self.window.devices.get(words[2]) if len(words) == 3 else None
        if len(words) == 3 and not device:
            return True
        devices = [device] if device else self.devices()
        if words[1] == "end":
            self.stop(devices, device is None)
        else:
            self.start(devices, words[1], device is None)
        return True

    def test_state(self):
        return {"mode": self.room_mode, "active": self.active(), "listening": self.listening,
                "viewers": self.viewers, "banner": bool(self.banners) and self.banners[0].get_revealed(),
                "devices": {d.name: {"show": d.show, "shown": d.shown} for d in self.devices()}}
