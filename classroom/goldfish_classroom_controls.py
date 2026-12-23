"""What a controlling device can do on a pupil device besides looking and
locking (goldfish-classroomd, root): switch it off or restart it, block its
internet, lock its network drives, block LocalSend, removable storage
and media devices, switch its web filter on; and the sign ("Melden") its pupil
raises. All of it arrives over the same authenticated connection as the
lock (SSH with the school's key, see goldfish-classroomd); nothing of it can
be changed by the pupil, except raising and taking back the sign.

Messages from a controlling device:
    {"cmd": "power", "action": "poweroff"|"reboot", "notice": bool}
                                        notice (the school server's
                                        command): a notification on the
                                        screen first, NOTICE_SECONDS later
                                        the action
    {"cmd": "update"}                   what "Check for updates now" of
                                        Device Info starts (its socket)
    {"cmd": "internet", "on": bool}     on: the internet is blocked
    {"cmd": "drives", "on": bool}       on: the network drives are locked
    {"cmd": "localsend", "on": bool}    on: LocalSend is blocked
    {"cmd": "storage", "on": bool}      on: removable storage is blocked
    {"cmd": "media", "on": bool}        on: media devices are blocked
    {"cmd": "webfilter", "on": bool, "settings": {...}}   the web filter and
                                        what it blocks or allows
                                        (goldfish_classroom_webfilter.py)
    {"cmd": "clear-sign"}
Added to the device's "state" message:
    "internet", "drives", "localsend", "storage", "media", "webfilter":
    bool; "webfilter_closed": how often a Firefox without the web filter was
    closed; "sign": a
    name of goldfish_classroom_signs or ""; "sign_age": seconds since the sign was raised; "room", "seat";
    "macs": the wired MAC addresses (for switching it on, see
    goldfish_classroom_wol.py).

Power: systemctl start poweroff.target|reboot.target
--job-mode=replace-irreversibly, so that no program of the session can hold
it up. "systemctl reboot" goes through logind, which refuses while a program
holds a "block" inhibitor (systemd-inhibit(1)), and since systemd 257 even
root's --check-inhibitors=no needs a polkit rule; starting the target with
the manager is what systemctl itself does without logind (systemctl(1)),
and the system still shuts down cleanly. The answer goes out first.

Internet: the firewalld policy goldfish-classroom-nointernet (HOST to ANY,
target REJECT, local networks accepted; system/goldfish-classroom-
nointernet.xml) is shipped disabled (<disable/>). Blocking removes the
"disable" in the runtime configuration only (firewall-cmd --policy ...
--remove-disable, without --permanent), so a restart, or a reload of
firewalld, ends it: the device then works on its own again. While the block
is meant to be on, a reload of firewalld (signal Reloaded) or a new start
of it puts it back. Connections that were open before the block are ended
(ss -K): firewalld lets packets of established connections through before
any policy.

Network drives: the property DrivesLocked; "Meine Dateien"
(netdrives/goldfish-netdrives, in the pupil's session) disconnects the drives
and refuses to sign in while it is true.

LocalSend (a switch of its own since 21 Dec 2026): the firewalld policies
goldfish-classroom-nolocalsend-in and -out (system/goldfish-classroom-
nolocalsend-*.xml) reject what comes in to or goes out to port 53317 (TCP
and UDP), LocalSend's port for its announcements (multicast), its API and
its transfers; property LocalSendBlocked. Like the internet block, they are
shipped disabled and only enabled in the runtime configuration, put back
after a reload or a new start of firewalld while the block is meant to be
on, and open connections to or from that port are ended. With the block,
a running LocalSend of the shared account is ended (flatpak kill, as that
account). The block is reported as on only while both policies are on. A
restarted daemon starts with it off, as with the network drives.

Removable storage (USB sticks, external disks, SD cards) and media devices
(phones, cameras, players over MTP or PTP): goldfish_classroom_devices.py,
a polkit rule and a udev rule below /run; properties StorageBlocked and
MediaBlocked. A restarted daemon finds them by their files.

Web filter (22 Dec 2026): goldfish_classroom_webfilter_pupil.py, the service
that the extension in Firefox asks; while it is on, only the school's
programs run. Property WebfilterOn. A restarted daemon goes on with it.

D-Bus (read by the extension, see io.github.wi_wissen.GoldfishOS.Classroom.conf):
    properties InternetBlocked (b), DrivesLocked (b), LocalSendBlocked (b),
    StorageBlocked (b), MediaBlocked (b), WebfilterOn (b), Sign (s)
    method SetSign(s): only the shared account schule, only while a
    controlling device is connected; "" takes the sign back.
    property User (s), method SetUser(s): who is signed in to "Meine
    Dateien" (netdrives tells it; only the shared account may), shown on the
    device's tile; "" signed out. Added to the state as "user".
All of it lives in memory: after a restart nothing is blocked or raised.
"""

import os
import pwd
import subprocess
import sys
import threading
import time

from gi.repository import Gio, GLib

sys.path.insert(0, "/usr/lib/goldfish")
import goldfish_classroom as gc  # noqa: E402
import goldfish_classroom_devices as devices  # noqa: E402
import goldfish_classroom_signs as signs  # noqa: E402
import goldfish_classroom_webfilter_pupil as webfilter  # noqa: E402
import goldfish_classroom_wol as wol  # noqa: E402

POLICY = "goldfish-classroom-nointernet"
# LocalSend (part of the block "drives"): incoming and outgoing.
LOCALSEND_POLICIES = ("goldfish-classroom-nolocalsend-in", "goldfish-classroom-nolocalsend-out")
LOCALSEND_APP = "org.localsend.localsend_app"
LOCALSEND_PORT = 53317
FIREWALLD = "org.fedoraproject.FirewallD1"
SYSTEMCTL = "/usr/bin/systemctl"
POWER_ACTIONS = ("poweroff", "reboot")
POWER_DELAY_MS = 700
NOTICE_SECONDS = 60
CHECK_NOW_SOCKET = "/run/goldfish/check-now.sock"
NOTICE_TEXT = {"reboot": ("Neustart in 60 Sekunden", "Bitte die Arbeit speichern."),
               "poweroff": ("Ausschalten in 60 Sekunden", "Bitte die Arbeit speichern.")}
# Local networks: what stays reachable while the internet is blocked. The
# same list is in the policy file; ss -K ends every other connection.
LOCAL_V4 = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "127.0.0.0/8",
            "224.0.0.0/4", "255.255.255.255/32")
LOCAL_V6 = ("fc00::/7", "fe80::/10", "ff00::/8", "::1/128")

PROPERTIES_XML = """
    <property name="InternetBlocked" type="b" access="read"/>
    <property name="DrivesLocked" type="b" access="read"/>
    <property name="LocalSendBlocked" type="b" access="read"/>
    <property name="StorageBlocked" type="b" access="read"/>
    <property name="MediaBlocked" type="b" access="read"/>
    <property name="WebfilterOn" type="b" access="read"/>
    <property name="Sign" type="s" access="read"/>
    <method name="SetSign"><arg type="s" name="sign" direction="in"/></method>
    <property name="User" type="s" access="read"/>
    <method name="SetUser"><arg type="s" name="user" direction="in"/></method>"""
PROPERTY_TYPES = {"InternetBlocked": "b", "DrivesLocked": "b", "LocalSendBlocked": "b", "StorageBlocked": "b",
                  "MediaBlocked": "b", "WebfilterOn": "b", "Sign": "s", "User": "s"}
# The blocks of goldfish_classroom_devices.py and the web filter: command and
# state key -> property.
DEVICE_BLOCKS = {"storage": "StorageBlocked", "media": "MediaBlocked", "webfilter": "WebfilterOn"}
MAX_USER = 64


def log(text):
    print(text, flush=True)


def kill_filter():
    """ss's filter for the sockets of connections outside the local networks."""
    nets = [f"dst {n}" for n in LOCAL_V4] + [f"dst [{n}]" for n in LOCAL_V6]
    return "not ( " + " or ".join(nets) + " )"


class Controls:
    def __init__(self, daemon):
        self.daemon = daemon
        self.internet = False
        self.drives = False
        self.localsend = False       # LocalSend's firewall policies are on
        self.want_localsend = False  # what the controlling device asked for last
        self.localsend_busy = False
        # Removable storage and media devices: their files below /run say
        # whether they are blocked (a restarted daemon keeps them).
        self.storage = devices.storage_blocked()
        self.media = devices.media_blocked()
        self.filter = webfilter.Webfilter(gc.SHARED_USER, lambda: GLib.idle_add(self.filter_closed))
        self.webfilter = self.filter.on
        self.device_busy = {}        # key -> a thread works on it
        self.device_next = {}        # key -> what was asked for meanwhile
        self.sign = ""
        self.sign_since = 0.0
        self.user = ""               # who is signed in to "Meine Dateien" (netdrives), for the tile
        self.want_internet = False   # what the controlling device asked for last
        self.firewall_busy = False
        # GOLDFISH_CLASSROOM_TEST_SYS_NET: TEST ONLY, a made-up /sys/class/net.
        self.macs = wol.wired_macs(os.environ.get("GOLDFISH_CLASSROOM_TEST_SYS_NET", "/sys/class/net"))
        self.shared_uid = None
        try:
            self.shared_uid = pwd.getpwnam(gc.SHARED_USER).pw_uid
        except KeyError:
            pass

    # --- D-Bus -------------------------------------------------------------------

    def on_bus(self, connection):
        """Called when the daemon has its bus name: watches firewalld and
        reads whether the block is on (a restarted daemon keeps it)."""
        self.connection = connection
        connection.signal_subscribe(FIREWALLD, "org.fedoraproject.FirewallD1", "Reloaded", None, None,
                                    Gio.DBusSignalFlags.NONE, lambda *_a: self.firewall_restarted("reloaded"))
        Gio.bus_watch_name_on_connection(connection, FIREWALLD, Gio.BusNameWatcherFlags.NONE,
                                         lambda *_a: self.firewall_restarted("started"), None)
        self.run_firewall("query")
        self.run_localsend(False)   # a restarted daemon starts without the LocalSend block

    def has_property(self, name):
        return name in PROPERTY_TYPES

    def get_property(self, name):
        value = {"InternetBlocked": self.internet, "DrivesLocked": self.drives, "LocalSendBlocked": self.localsend,
                 "StorageBlocked": self.storage, "MediaBlocked": self.media,
                 "WebfilterOn": self.webfilter, "Sign": self.sign, "User": self.user}[name]
        return GLib.Variant(PROPERTY_TYPES[name], value)

    def changed(self, *names):
        connection = getattr(self, "connection", None)
        if connection:
            values = {name: self.get_property(name) for name in names}
            connection.emit_signal(None, gc.OBJECT_PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                                   GLib.Variant("(sa{sv}as)", (gc.INTERFACE, values, [])))
        self.daemon.broadcast_state()

    def method_call(self, connection, sender, _path, _interface, method, parameters, invocation):
        if method not in ("SetSign", "SetUser"):
            invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)
            return
        try:
            uid = connection.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                       "GetConnectionUnixUser", GLib.Variant("(s)", (sender,)),
                                       GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 5000, None).unpack()[0]
        except GLib.Error:
            uid = None
        sign = parameters.unpack()[0]
        if uid is None or uid != self.shared_uid:
            invocation.return_dbus_error("org.freedesktop.DBus.Error.AccessDenied",
                                         "Only the shared account raises a sign." if method == "SetSign" else
                                         "Only the shared account says who is signed in.")
            return
        if method == "SetUser":
            user = "".join(ch for ch in sign if ch.isprintable()).strip()[:MAX_USER]
            invocation.return_value(None)
            if user != self.user:
                self.user = user
                log(f"signed in to Meine Dateien: {user}" if user else "signed out of Meine Dateien")
                self.changed("User")
            return
        if sign and sign not in signs.NAMES:
            invocation.return_dbus_error("org.freedesktop.DBus.Error.InvalidArgs", f"No sign {sign!r}.")
            return
        if sign and not self.daemon.viewers:
            invocation.return_dbus_error("org.freedesktop.DBus.Error.Failed",
                                         "No controlling device is connected.")
            return
        invocation.return_value(None)
        self.set_sign(sign)

    # --- State -------------------------------------------------------------------

    def state(self):
        return {"internet": self.internet, "drives": self.drives, "localsend": self.localsend,
                "storage": self.storage, "media": self.media, "webfilter": self.webfilter,
                "webfilter_closed": self.filter.closed, "sign": self.sign, "user": self.user,
                "sign_age": round(time.monotonic() - self.sign_since, 1) if self.sign else 0,
                "room": self.daemon.room, "seat": self.daemon.seat, "macs": self.macs}

    def filter_closed(self):
        """A Firefox without the web filter was closed."""
        self.daemon.broadcast_state()
        return False

    def set_sign(self, sign):
        if sign == self.sign:
            return
        if sign and not self.sign:
            self.sign_since = time.monotonic()   # a changed sign keeps its place
        self.sign = sign
        log(f"sign: {sign or 'none'}")
        self.changed("Sign")

    def last_viewer_gone(self):
        """No controlling device is connected any more: nobody sees the
        sign, and the pupil cannot take it back (no indicator)."""
        self.set_sign("")

    # --- Commands of a controlling device ---------------------------------------------

    def command(self, header):
        """True if HEADER was one of these commands."""
        cmd = header.get("cmd")
        if cmd == "power":
            action = header.get("action")
            if action in POWER_ACTIONS:
                if header.get("notice"):
                    self.power_with_notice(action)
                else:
                    self.power(action)
        elif cmd == "update":
            self.update_now()
        elif cmd == "internet":
            self.want_internet = bool(header.get("on"))
            self.run_firewall("block" if self.want_internet else "unblock")
        elif cmd == "drives":
            on = bool(header.get("on"))
            if on != self.drives:
                self.drives = on
                log("network drives locked" if on else "network drives unlocked")
                self.changed("DrivesLocked")
            else:
                self.daemon.broadcast_state()
        elif cmd == "localsend":
            self.want_localsend = bool(header.get("on"))
            self.run_localsend(self.want_localsend)
        elif cmd in DEVICE_BLOCKS:
            self.run_device_block(cmd, bool(header.get("on")), header.get("settings"))
        elif cmd == "clear-sign":
            self.set_sign("")
        else:
            return False
        return True

    def power_with_notice(self, action):
        """The school server's restart or switch-off: a notification in the
        graphical sessions, the action NOTICE_SECONDS later."""
        if getattr(self, "notice_pending", None):
            log(f"{action} requested again; the notice of {self.notice_pending} is running")
            return
        self.notice_pending = action
        log(f"{action} in {NOTICE_SECONDS} s requested by the school server; notice shown")
        title, body = NOTICE_TEXT[action]
        threading.Thread(target=notify_sessions, args=(title, body), daemon=True).start()

        def due():
            self.notice_pending = None
            self.power(action)
            return False
        GLib.timeout_add_seconds(NOTICE_SECONDS, due)

    def update_now(self):
        """Ask for "Check for updates now" (goldfish-check-now.socket, which
        accepts root): it starts the image and the app update, and refuses a
        second check within five minutes by itself."""
        def run():
            import socket
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                    connection.settimeout(3 * 3600)
                    connection.connect(CHECK_NOW_SOCKET)
                    log("update check requested by the school server")
                    answer = connection.makefile("r", encoding="utf-8").readline().strip()
                log(f"update check finished: {answer}")
            except OSError as error:
                log(f"update check could not be started: {error}")
        threading.Thread(target=run, daemon=True).start()

    def power(self, action):
        log(f"{action} requested by a controlling device")
        for viewer in list(self.daemon.viewers):
            viewer.send({"type": "power", "action": action})

        def run():
            try:
                subprocess.Popen([SYSTEMCTL, "start", f"{action}.target",
                                  "--job-mode=replace-irreversibly", "--no-block"],
                                 stdin=subprocess.DEVNULL)
            except OSError as error:
                log(f"{action} failed: {error}")
            return False
        GLib.timeout_add(POWER_DELAY_MS, run)

    # --- Removable storage, media devices, web filter --------------------------------

    def run_device_block(self, key, on, settings=None):
        """Switches removable storage, media devices or the web filter in a
        thread (unmounting and udev take a moment); the result comes back in the
        main loop. One at a time per block; the last wish wins."""
        if self.device_busy.get(key):
            self.device_next[key] = (on, settings)
            return
        self.device_busy[key] = True
        self.device_next.pop(key, None)

        def work():
            if key == "storage":
                blocked = devices.block_storage(getattr(self, "connection", None), gc.SHARED_USER, on)
            elif key == "media":
                blocked = devices.block_media(self.shared_uid, on)
            else:
                blocked = self.filter.set(on, settings)
            GLib.idle_add(done, blocked)

        def done(blocked):
            self.device_busy[key] = False
            if blocked != getattr(self, key):
                setattr(self, key, blocked)
                self.changed(DEVICE_BLOCKS[key])
            else:
                self.daemon.broadcast_state()
            if key in self.device_next:
                self.run_device_block(key, *self.device_next[key])
            return False

        threading.Thread(target=work, daemon=True).start()

    # --- The firewall ----------------------------------------------------------------

    def firewall_restarted(self, how):
        if self.want_internet or self.internet:
            log(f"firewalld {how}: the internet block is put back")
            self.run_firewall("block")
        elif getattr(self, "connection", None):
            self.run_firewall("query")
        if self.want_localsend:
            log(f"firewalld {how}: the LocalSend block is put back")
        self.run_localsend(self.want_localsend)

    def run_localsend(self, on):
        """Blocks (True) or unblocks (False) LocalSend in a thread; the
        result comes back in the main loop. One at a time; the last wish
        wins."""
        if self.localsend_busy:
            self.localsend_next = (on,)
            return
        self.localsend_busy = True
        self.localsend_next = None

        def work():
            blocked = localsend_firewall(on)
            if blocked and on:
                end_localsend(self.shared_uid)
            GLib.idle_add(done, blocked)

        def done(blocked):
            self.localsend_busy = False
            if blocked != self.localsend:
                self.localsend = blocked
                log("LocalSend blocked" if blocked else "LocalSend not blocked")
                self.changed("LocalSendBlocked")
            else:
                self.daemon.broadcast_state()
            if self.localsend_next:
                self.run_localsend(self.localsend_next[0])
            return False

        threading.Thread(target=work, daemon=True).start()

    def run_firewall(self, what):
        """Runs firewall-cmd in a thread (it takes a moment); the result
        comes back in the main loop. One at a time; the last wish wins."""
        if self.firewall_busy:
            self.firewall_next = what
            return
        self.firewall_busy = True
        self.firewall_next = None

        def work():
            blocked = firewall(what)
            GLib.idle_add(done, blocked)

        def done(blocked):
            self.firewall_busy = False
            if blocked is not None and blocked != self.internet:
                self.internet = blocked
                log("internet blocked" if blocked else "internet not blocked")
                self.changed("InternetBlocked")
            else:
                self.daemon.broadcast_state()
            if self.firewall_next:
                self.run_firewall(self.firewall_next)
            return False

        threading.Thread(target=work, daemon=True).start()


def firewall_cmd(*args, policy=POLICY):
    try:
        return subprocess.run(["firewall-cmd", "--policy", policy, *args], capture_output=True, text=True,
                              timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as error:
        log(f"firewall-cmd {' '.join(args)}: {error}")
        return None


def firewall(what):
    """block, unblock or query; returns whether the block is on now, or
    None if firewalld cannot be asked."""
    if what in ("block", "unblock"):
        result = firewall_cmd("--remove-disable" if what == "block" else "--add-disable")
        if result is not None and result.returncode != 0:
            log(f"firewall-cmd ({what}): {result.stderr.strip() or result.stdout.strip()}")
    result = firewall_cmd("--query-disable")
    if result is None or result.stdout.strip() not in ("yes", "no"):
        if result is not None:
            log(f"firewall-cmd --query-disable: {result.stderr.strip()}")
        return None
    blocked = result.stdout.strip() == "no"
    if blocked and what == "block":
        # End the connections that were open before (TCP and connected UDP).
        try:
            out = subprocess.run(["ss", "-K", "-n", "-t", "-u", "state", "established", kill_filter()],
                                 capture_output=True, text=True, timeout=30)
            ended = max(0, len(out.stdout.strip().splitlines()) - 1)
            log(f"internet block: {ended} open connection(s) ended" if out.returncode == 0
                else f"ss -K: {out.stderr.strip()}")
        except (OSError, subprocess.SubprocessError) as error:
            log(f"ss -K: {error}")
    return blocked


def localsend_enabled(policy):
    """Whether POLICY is enabled at runtime; None if firewalld cannot say."""
    result = firewall_cmd("--query-disable", policy=policy)
    if result is None or result.stdout.strip() not in ("yes", "no"):
        if result is not None:
            log(f"firewall-cmd --policy {policy} --query-disable: {result.stderr.strip()}")
        return None
    return result.stdout.strip() == "no"


def localsend_firewall(on):
    """Enables (True) or disables (False) both LocalSend policies at runtime.
    Returns True only if both are enabled, else
    False (also if firewalld cannot be asked: without firewalld none of its
    rules are in force). Only one of them on counts as off and is disabled
    again."""
    states = {policy: localsend_enabled(policy) for policy in LOCALSEND_POLICIES}
    for policy, enabled in states.items():
        if enabled is not None and enabled != on:
            result = firewall_cmd("--remove-disable" if on else "--add-disable", policy=policy)
            if result is not None and result.returncode != 0:
                log(f"firewall-cmd --policy {policy}: {result.stderr.strip() or result.stdout.strip()}")
    states = {policy: localsend_enabled(policy) for policy in LOCALSEND_POLICIES}
    values = set(states.values())
    if values == {True}:
        if on:
            # End the connections to or from LocalSend's port that were open before.
            try:
                out = subprocess.run(["ss", "-K", "-n", "-t", "-u",
                                      f"( dport = :{LOCALSEND_PORT} or sport = :{LOCALSEND_PORT} )"],
                                     capture_output=True, text=True, timeout=30)
                if out.returncode != 0:
                    log(f"ss -K: {out.stderr.strip()}")
            except (OSError, subprocess.SubprocessError) as error:
                log(f"ss -K: {error}")
        return True
    if values != {False}:
        # Half a block is no block: what is on is switched off again.
        log(f"LocalSend's policies (enabled): {states}; not blocked")
        for policy, enabled in states.items():
            if enabled:
                firewall_cmd("--add-disable", policy=policy)
    return False


def end_localsend(uid):
    """Ends a running LocalSend of the shared account (flatpak kill, run as
    that account: Flatpak keeps its instances in the account's runtime
    directory)."""
    if uid is None:
        return
    try:
        result = subprocess.run(["runuser", "-u", gc.SHARED_USER, "--", "env", f"XDG_RUNTIME_DIR=/run/user/{uid}",
                                 "flatpak", "kill", LOCALSEND_APP], capture_output=True, text=True, timeout=30,
                                stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as error:
        log(f"flatpak kill {LOCALSEND_APP}: {error}")
        return
    if result.returncode == 0:
        log("LocalSend ended")
    elif "not running" not in result.stderr.lower():
        log(f"flatpak kill {LOCALSEND_APP}: {result.stderr.strip()}")


def notify_sessions(title, body):
    """A notification that stays (urgency critical) in every graphical
    session of a person on this device."""
    try:
        sessions = subprocess.run(["loginctl", "list-sessions", "--no-legend"], capture_output=True, text=True,
                                  timeout=10).stdout.split("\n")
    except (OSError, subprocess.TimeoutExpired):
        return
    for line in sessions:
        if not line.split():
            continue
        try:
            props = subprocess.run(["loginctl", "show-session", line.split()[0], "--property=Name",
                                    "--property=Class", "--property=Type"], capture_output=True, text=True,
                                   timeout=10).stdout
        except (OSError, subprocess.TimeoutExpired):
            continue
        values = dict(p.split("=", 1) for p in props.splitlines() if "=" in p)
        if values.get("Class") != "user" or values.get("Type") not in ("wayland", "x11") or not values.get("Name"):
            continue
        try:
            uid = pwd.getpwnam(values["Name"]).pw_uid
        except KeyError:
            continue
        result = subprocess.run(["runuser", "-u", values["Name"], "--", "env",
                                 f"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{uid}/bus",
                                 "notify-send", "--urgency=critical", "--app-name=Goldfish OS",
                                 "--icon=system-shutdown-symbolic", title, body],
                                capture_output=True, text=True)
        log(f"notice shown to {values['Name']}: {title}" if result.returncode == 0 else
            f"notice not shown to {values['Name']}: {result.stderr.strip()}")
