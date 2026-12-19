"""Shared parts of the classroom management of Goldfish OS (classroom/).

Paths, names and the message format between the programs:

    goldfish-classroom          the app "Klassenraum" (controlling side)
    goldfish-classroom-link     its root helper, started with pkexec: holds
                                the SSH connections to the devices
    goldfish-classroomd         the root service on every other device
                                (pupil side)
    goldfish-classroom-capture  takes the pictures of the screen, as schule,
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

# --- Paths -----------------------------------------------------------------------

CONFIG = "/etc/goldfish/config/classroom.json"
LIBEXEC = "/usr/libexec/goldfish-classroom"
# Written at every boot by goldfish-classroom-prepare (tmpfs, root):
RUN_DIR = "/run/goldfish-classroom"
KEY = RUN_DIR + "/key"                      # the school's key, root only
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

# A school with a school server (server/, stage S5 of the school server):
# the server holds the school's key as a certificate authority and no other
# device does. What the server issued to this device (root only, written
# by goldfish-server-client after each report): {"public_key": the school's
# public key, "host_key": the host public key it signed, "host_certificate"}.
SERVER_ISSUED = "/var/lib/goldfish/server/classroom.json"
# The teacher permission: a throw-away key and the OpenSSH user certificate
# the server signed for it (principal CERT_PRINCIPAL, valid until midnight).
# Written by the school server's device side while a Lehrer:in is signed in
# (or on a teacher PC); a restart empties /run.
TEACHER_DIR = "/run/goldfish-classroom-teacher"      # root only
TEACHER_KEY = TEACHER_DIR + "/key"
TEACHER_CERT = TEACHER_DIR + "/key-cert.pub"
# The polkit rule of a signed-in Lehrer:in: the same as a teacher PC's, in
# /run (polkitd reads /run/polkit-1/rules.d since polkit 124).
# Where the school server issues the permissions: the app opens on every
# device and asks for the admin password itself, which the server checks.
# Power only on a teacher PC of a school whose server issues the permissions:
# the school server's certificates for this principal are the only ones its
# sshd accepts; they reach goldfish-classroom-powerd and nothing else.
POWER_PRINCIPAL = "goldfish-power"
POWER_MARK = RUN_DIR + "/power"
POWER_SOCKET = "/run/goldfish-classroom-power.sock"
SERVER_RULE = "/etc/polkit-1/rules.d/09-goldfish-classroom-server.rules"
SESSION_TEACHER_RULE = "/run/polkit-1/rules.d/09-goldfish-classroom-teacher.rules"
CERT_PRINCIPAL = "goldfish-classroom"

SSH_USER = "goldfish-classroom"
SSH_PORT = 47100
SERVICE_TYPE = "_goldfish-classroom._tcp"
SHARED_USER = "schule"
# The large view: watch only, or with the controlling device's keyboard and
# mouse. The SSH command of its connection is "view <mode>".
VIEW_MODES = ("watch", "control")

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
    """(key, certificate or None) the root helper authenticates with: the
    school's key where this device holds it, else the teacher permission's
    throw-away key with its certificate; None without either."""
    if os.path.exists(KEY):
        return KEY, None
    if os.path.exists(TEACHER_KEY) and os.path.exists(TEACHER_CERT):
        return TEACHER_KEY, TEACHER_CERT
    return None


# --- Messages --------------------------------------------------------------------

MAX_HEADER = 64 * 1024
MAX_PAYLOAD = 8 * 1024 * 1024


class ProtocolError(Exception):
    pass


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
                if end < 0:
                    if len(self.buffer) > MAX_HEADER:
                        raise ProtocolError("header too long")
                    break
                try:
                    header = json.loads(bytes(self.buffer[:end]))
                except ValueError as error:
                    raise ProtocolError(f"not JSON: {error}") from None
                del self.buffer[:end + 1]
                if not isinstance(header, dict):
                    raise ProtocolError("header is not an object")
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
