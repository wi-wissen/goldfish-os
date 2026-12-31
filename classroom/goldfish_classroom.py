"""Shared parts of the classroom management of Goldfish OS (classroom/).

Paths, names and the message format between the programs:

    goldfish-classroom          the app "Klassenraum" (controlling side)
    goldfish-classroom-link     its root helper, started with pkexec: holds
                                the SSH connections to the devices
    goldfish-classroomd         the root service on every other device
                                (pupil side)
    goldfish-classroom-capture  takes the pictures of the screen, as guest,
                                and serves the large view (RFB, goldfish_rfb.py)
    goldfish-classroom-session  what sshd runs for a connection (as the
                                system user goldfish-classroom)

Every connection between them carries messages: a JSON object on one line
(UTF-8), followed by "size" bytes of data if the object has "size" (a
picture, or bytes of the large view). Nothing else is ever sent, except on
the large view's own SSH connection: after its first line it carries RFB.
"""

import json
import os
import re
import struct

# --- Paths -----------------------------------------------------------------------

CONFIG = "/etc/goldfish/config/classroom.json"
LIBEXEC = "/usr/libexec/goldfish-classroom"
# Written at every boot by goldfish-classroom-prepare (tmpfs, root):
RUN_DIR = "/run/goldfish-classroom"
KEY = RUN_DIR + "/key"                      # the school's key, root only: teacher PC, school server
KEY_STATE = RUN_DIR + "/state.json"         # goldfish_school_key.report()
KEY_FD = "GOLDFISH_CLASSROOM_KEY_FD"        # goldfish-classroom-unlock -> goldfish-classroom-link
KNOWN_HOSTS = RUN_DIR + "/known_hosts"      # "@cert-authority * <school key>"
PUPIL_MARK = RUN_DIR + "/pupil"             # this device is shown to others
TEACHER_MARK = RUN_DIR + "/teacher"         # this device is the teacher PC
# The teacher PC's polkit rule: written by goldfish-classroom-prepare on the
# teacher PC only (polkitd rereads its rules directories by itself).
TEACHER_RULE = "/etc/polkit-1/rules.d/09-goldfish-classroom-teacher.rules"
APP_LINK = RUN_DIR + "/goldfish-classroom"  # TryExec of the menu entry
CONTROL_SOCKET = RUN_DIR + "/control.sock"  # goldfish-classroomd <- sessions
VIEW_SOCKET = RUN_DIR + "/view.sock"        # goldfish-classroomd <- large views
# Public parts, for sshd (it reads them as the system user):
STATE_DIR = "/etc/goldfish/classroom"
SCHOOL_PUB = STATE_DIR + "/school.pub"
AUTHORIZED_KEYS = STATE_DIR + "/authorized_keys"
HOST_PUB = STATE_DIR + "/host_ed25519_key.pub"
HOST_CERT = STATE_DIR + "/host_ed25519_key-cert.pub"

# A school with a school server (server/, stage S5 of the school server).
# The classroom works without one too; the server adds the teacher
# permission: a throw-away key and the OpenSSH user certificate the server
# signed for it with the school's key (principal CERT_PRINCIPAL, valid until
# midnight). Written by the school server's device side while a Lehrer:in is
# signed in; a restart empties /run.
TEACHER_DIR = "/run/goldfish-classroom-teacher"      # root only
TEACHER_KEY = TEACHER_DIR + "/key"
TEACHER_CERT = TEACHER_DIR + "/key-cert.pub"
# Power only on a teacher PC paired with a school server (SERVER_PAIRING,
# kind "server"): certificates of the school's key for this principal are
# the only thing its sshd accepts; they reach goldfish-classroom-powerd and
# nothing else.
SERVER_PAIRING = "/var/lib/goldfish/server/pairing.json"
POWER_PRINCIPAL = "goldfish-power"
POWER_MARK = RUN_DIR + "/power"
POWER_SOCKET = "/run/goldfish-classroom-power.sock"
# The polkit rule of a signed-in Lehrer:in: the same as a teacher PC's, in
# /run (polkitd reads /run/polkit-1/rules.d since polkit 124).
SESSION_TEACHER_RULE = "/run/polkit-1/rules.d/09-goldfish-classroom-teacher.rules"
CERT_PRINCIPAL = "goldfish-classroom"

SSH_USER = "goldfish-classroom"
SSH_PORT = 47100
SERVICE_TYPE = "_goldfish-classroom._tcp"
SHARED_USER = "guest"
# The large view: watch only, or with the controlling device's keyboard and
# mouse. The SSH command of its connection is "view <mode>".
VIEW_MODES = ("watch", "control")
# "Bildschirm zeigen", the other direction: the SSH command "view show"
# carries the teacher's screen to the device (goldfish_classroom_show.py),
# which shows it in one of SHOW_MODES (goldfish_classroom_show_pupil.py).
SHOW = "show"
SHOW_MODES = ("fullscreen", "window")


def show_socket(runtime_dir):
    """Where the sending side of "Bildschirm zeigen" listens, in the runtime
    directory of the teacher's session (/run/user/<uid>)."""
    return runtime_dir + "/goldfish-classroom-show.sock"


BUS_NAME = "io.github.wi_wissen.GoldfishOS.Classroom"
OBJECT_PATH = "/io/github/wi_wissen/GoldfishOS/Classroom"
INTERFACE = "io.github.wi_wissen.GoldfishOS.Classroom1"

# The polkit rule that lets the local, active session start the app's root
# helper without a password. Plain ECMAScript 5, as polkit's engine needs.
TEACHER_RULE_TEMPLATE = """\
// Written by {writer}: {why}
polkit.addRule(function(action, subject) {{
    if (action.id == "io.github.wi_wissen.GoldfishOS.classroom" && subject.local && subject.active) {{
        return polkit.Result.YES;
    }}
    return polkit.Result.NOT_HANDLED;
}});
"""


def teacher_rule(writer, why):
    return TEACHER_RULE_TEMPLATE.format(writer=writer, why=why)


def identity():
    """(key, certificate or None) the root helper authenticates with; None
    without any. After goldfish-classroom-unlock the school's key that the
    admin password opened, in the memory it handed over; on a teacher PC the
    school's key; while a Lehrer:in is signed in to the school server, the
    throw-away key with its certificate, so that the permission ends on the
    pupil side too when the certificate expires."""
    if not os.path.exists(KNOWN_HOSTS):
        return None
    if os.environ.get(KEY_FD, "").isdigit():
        # This process's own descriptor, for the ssh processes it starts.
        return f"/proc/{os.getpid()}/fd/{os.environ[KEY_FD]}", None
    if os.path.exists(TEACHER_MARK):
        return (KEY, None) if os.path.exists(KEY) else None
    if os.path.exists(TEACHER_KEY) and os.path.exists(TEACHER_CERT):
        return TEACHER_KEY, TEACHER_CERT
    return None


def needs_password():
    """Whether Klassenraum needs the admin password on this device. For the
    app: every account sees that these paths exist, not what they hold."""
    if os.path.exists(TEACHER_MARK):
        return not os.path.exists(KEY)
    return not os.path.exists(TEACHER_DIR)


# --- What a device offers -----------------------------------------------------------

# Tablets with Android (https://github.com/wi-wissen/guppy) speak the same
# protocol. A device says in its state what it is and what it offers:
#     "platform": "goldfish"|"android", "features": ["lock", ...]
# and the app hides what a device does not offer. A device that sends no
# list (Goldfish OS before 27 Dec 2026) offers what Goldfish OS offers.
FEATURES = ("lock", "internet", "webfilter", "drives", "localsend", "storage", "media", "reboot", "poweroff",
            "wake", "sign", "show", "control")
# What only the other platform has: {"cmd": "reset"} resets the device
# without a restart; {"cmd": "kiosk", "packages": [...], "minutes": n} leaves
# only these apps for n minutes (no packages: the end of it). Such a device
# adds to its state "kiosk", the apps in force, and "kiosk_apps", what can be
# chosen: [{"package": "org.example.app", "name": "Example"}].
# A tablet may offer more to restrict it to: "kiosk_offers": {"home": true (what
# the school has put on the start page), "sets": ["Klassenarbeit", ...] (the
# school's lists, by name; what is in them only the tablet knows), "pages":
# [{"address": "https://...", "name": "..."}]}. Then the command takes "home":
# true or "set": "Klassenarbeit" instead of packages, or "addresses" beside
# them, and the state says "kiosk_home", "kiosk_set" and "kiosk_addresses". A
# tablet without "kiosk_offers" would take home or set for the end of it.
# With "icons": true in its offers it answers {"cmd": "kiosk-icons", "packages":
# [...], "addresses": [...]} with one message for each of them that has an icon:
# {"type": "icon", "package"|"address": "..."} and 64 x 64 pixels, 4 bytes each
# (red, green, blue, opacity). Plain pixels: a file could attack its decoder.
# "incomplete": ["files", ...] in its state says what of the blocks in force it
# cannot enforce: "files" is the app for files of Android, which it could not
# stop. An app that does not know a reason still warns.
ANDROID_FEATURES = ("reset", "kiosk")
# "Meine Dateien" of a tablet among its apps. Without it in a restriction the
# other apps get no dialog to open or save a file.
TABLET_FILES = "io.github.wi_wissen.goldfish"
PLATFORM = "goldfish"
MAX_KIOSK_APPS = 60
MAX_KIOSK_SETS = 100
MAX_KIOSK_PAGES = 40    # with their addresses they must fit into MAX_HEADER beside the apps
MAX_ADDRESS = 300
KIOSK_MINUTES = (1, 480)
ICON_SIZE = 64
PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+")
ADDRESS = re.compile(r"https?://[^/?#@\s\\]+([/?#]\S*)?", re.IGNORECASE)


def features(state):
    """What the device offers that sent STATE, as a frozenset."""
    listed = state.get("features")
    if not isinstance(listed, list):
        return frozenset(FEATURES)
    return frozenset(name for name in FEATURES + ANDROID_FEATURES if name in listed)


def kiosk_packages(value):
    """The valid Android app IDs of a list, each once."""
    names = value[:MAX_KIOSK_APPS] if isinstance(value, list) else []
    return list(dict.fromkeys(name for name in names
                              if isinstance(name, str) and len(name) <= 223 and PACKAGE.fullmatch(name)))


def kiosk_name(value):
    """A name of at most 40 characters without anything invisible, or ""."""
    return "".join(ch for ch in value[:200] if ch.isprintable()).strip()[:40].strip() if isinstance(value, str) else ""


def kiosk_addresses(value):
    """The valid addresses of websites of a list, each once."""
    listed = value[:MAX_KIOSK_PAGES] if isinstance(value, list) else []
    return list(dict.fromkeys(entry for entry in listed if isinstance(entry, str) and len(entry) <= MAX_ADDRESS
                              and entry.isprintable() and ADDRESS.fullmatch(entry)))


def kiosk_offers(value):
    """"kiosk_offers" of a state as {"home": bool, "sets": [name], "pages": {address: name}, "icons": bool}."""
    value = value if isinstance(value, dict) else {}
    sets, pages = value.get("sets"), {}
    listed = value.get("pages")
    for entry in listed[:MAX_KIOSK_PAGES] if isinstance(listed, list) else []:
        address = kiosk_addresses([entry.get("address")]) if isinstance(entry, dict) else []
        if address:
            pages[address[0]] = kiosk_name(entry.get("name")) or address[0]
    names = [kiosk_name(name) for name in sets[:MAX_KIOSK_SETS]] if isinstance(sets, list) else []
    return {"home": value.get("home") is True, "sets": list(dict.fromkeys(filter(None, names))), "pages": pages,
            "icons": value.get("icons") is True}


def kiosk_command(message):
    """The command "kiosk" with valid values only. Whoever asks for the start
    page or a set gets just that; a broken name must not become the end."""
    minutes = kiosk_minutes(message.get("minutes"))
    if message.get("home") is True:
        return {"cmd": "kiosk", "home": True, "minutes": minutes}
    if "set" in message:
        name = kiosk_name(message["set"])
        return {"cmd": "kiosk", "set": name, "minutes": minutes} if name else None
    command = {"cmd": "kiosk", "packages": kiosk_packages(message.get("packages")), "minutes": minutes}
    addresses = kiosk_addresses(message.get("addresses"))
    return {**command, "addresses": addresses} if addresses else command


def incomplete(value):
    """The reasons in "incomplete" of a state, each once."""
    listed = value[:8] if isinstance(value, list) else []
    return list(dict.fromkeys(it for it in listed if isinstance(it, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,30}", it)))


def kiosk_icons_command(message):
    """The command "kiosk-icons" with valid values only; None if nothing is left."""
    command = {"cmd": "kiosk-icons", "packages": kiosk_packages(message.get("packages")),
               "addresses": kiosk_addresses(message.get("addresses"))}
    return command if command["packages"] or command["addresses"] else None


def kiosk_icon(header, payload):
    """An icon of a tablet as (package or address, pixels); None: not a valid one."""
    key = kiosk_packages([header.get("package")]) or kiosk_addresses([header.get("address")])
    if not key or payload is None or len(payload) != ICON_SIZE * ICON_SIZE * 4:
        return None
    return key[0], payload


def kiosk_apps(value):
    """The list "kiosk_apps" of a state as {package: name}."""
    result = {}
    for entry in value[:MAX_KIOSK_APPS] if isinstance(value, list) else []:
        package = kiosk_packages([entry.get("package")]) if isinstance(entry, dict) else []
        if package:
            result[package[0]] = kiosk_name(entry.get("name")) or package[0]
    return result


def kiosk_minutes(value):
    low, high = KIOSK_MINUTES
    return max(low, min(high, value)) if isinstance(value, int) and not isinstance(value, bool) else 60


# --- Messages --------------------------------------------------------------------

MAX_HEADER = 64 * 1024
MAX_PAYLOAD = 8 * 1024 * 1024
# How deep a header may be nested (objects and lists); ours need 4.
MAX_DEPTH = 16
# A picture for the overview (the devices send 480 pixels width).
MAX_THUMB_SIDE, MAX_THUMB_BYTES = 2048, 1024 * 1024


class ProtocolError(Exception):
    pass


def _depth_ok(value, left=MAX_DEPTH):
    if not isinstance(value, (dict, list)):
        return True
    return left > 0 and all(_depth_ok(v, left - 1) for v in (value.values() if isinstance(value, dict) else value))


def webp_size(data):
    """(width, height) in the header of a WebP picture; None if DATA is
    anything else or an animation."""
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP" \
            or struct.unpack("<I", data[4:8])[0] + 8 > len(data):
        return None
    kind = data[12:16]
    if kind == b"VP8 " and not data[20] & 1 and data[23:26] == b"\x9d\x01\x2a":
        width, height = struct.unpack("<HH", data[26:30])
        return width & 0x3fff, height & 0x3fff
    if kind == b"VP8L" and data[20] == 0x2f:
        bits = struct.unpack("<I", data[21:25])[0]
        return (bits & 0x3fff) + 1, (bits >> 14 & 0x3fff) + 1
    if kind == b"VP8X" and not data[20] & 0x02:
        return int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
    return None


def thumb_ok(payload):
    """Whether a device's overview picture may go to the picture loader: only
    WebP, and no larger than MAX_THUMB_SIDE and MAX_THUMB_BYTES."""
    size = webp_size(payload) if len(payload) <= MAX_THUMB_BYTES else None
    return size is not None and 0 < size[0] <= MAX_THUMB_SIDE and 0 < size[1] <= MAX_THUMB_SIDE


def encode(header, payload=None):
    """One message as bytes."""
    header = dict(header)
    if payload is not None:
        header["size"] = len(payload)
    data = json.dumps(header, separators=(",", ":")).encode() + b"\n"
    return data + payload if payload is not None else data


class Reader:
    """Splits a byte stream into messages: feed() returns the complete
    messages as (header, payload) pairs, payload None without "size"."""

    def __init__(self):
        self.buffer = bytearray()
        self.header = None

    def feed(self, data):
        self.buffer += data
        messages = []
        while True:
            if self.header is None:
                end = self.buffer.find(b"\n")
                if (len(self.buffer) if end < 0 else end) > MAX_HEADER:
                    raise ProtocolError("header too long")
                if end < 0:
                    break
                try:
                    header = json.loads(bytes(self.buffer[:end]))
                except ValueError as error:
                    raise ProtocolError(f"not JSON: {error}") from None
                except RecursionError:
                    raise ProtocolError("header nested too deeply") from None
                del self.buffer[:end + 1]
                if not isinstance(header, dict):
                    raise ProtocolError("header is not an object")
                if not _depth_ok(header):
                    raise ProtocolError("header nested too deeply")
                size = header.get("size")
                if size is None:
                    messages.append((header, None))
                    continue
                if not isinstance(size, int) or not 0 <= size <= MAX_PAYLOAD:
                    raise ProtocolError("bad size")
                self.header = header
            size = self.header["size"]
            if len(self.buffer) < size:
                break
            payload = bytes(self.buffer[:size])
            del self.buffer[:size]
            messages.append((self.header, payload))
            self.header = None
        return messages


def seat_key(seat):
    """Sort key of a seat number: numbers by value, then the rest by text."""
    text = str(seat)
    digits = "".join(ch for ch in text if ch.isdigit())
    return (int(digits) if digits else 10 ** 9, text)
