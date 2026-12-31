"""Two blocks of the classroom management for what is plugged into a pupil
device (goldfish-classroomd, root; used by goldfish_classroom_controls.py):
removable storage and media devices. Added on 19 Dec 2026.

Both are files below /run only: a restart lifts them, like the internet
block, and the device then works on its own again. Neither touches the
account admin, webcams, microphones, headsets, keyboards or mice.

Removable storage ("USB-Sticks gesperrt"): USB sticks, external disks, SD
cards. They are mounted through udisks2, which asks polkit with the details
of the drive (udisksdaemonutil.c: "drive.removable" is "true" for a drive
with removable media or on a hotpluggable bus; udisks2's Drive:Removable).
The block is a polkit rule in /run/polkit-1/rules.d (polkit(8): read like
/etc/polkit-1/rules.d, and watched for changes) that answers "no" to the
shared account for every udisks2 action on such a drive, except ejecting and
powering it off: no mounting, no unlocking, no formatting, and no question
for the admin password that would invite guessing. What the shared account
has mounted from such a drive is unmounted (udisks2, Filesystem.Unmount; an
unlocked encrypted stick is locked again).

Media devices ("Mediengeräte gesperrt"): phones, cameras and players that
offer their files over MTP or PTP (gvfs's mtp and gphoto2 in Files). Such a
USB device node belongs to root; the person at the screen opens it through
an ACL that udev's builtin "uaccess" sets for devices with the tag
"uaccess" (systemd's 70-uaccess.rules: ID_PTP_MTP, ID_GPHOTO2,
ID_MEDIA_PLAYER; libmtp's rules set ID_MTP_DEVICE and ID_MEDIA_PLAYER;
73-seat-late.rules runs the builtin; logind sets the ACL again at a change
of session, only for devices that still have the tag). The block is a udev
rule in /run/udev/rules.d between the two files that takes the tag away
from these devices, removes the ACL (setfacl -b) and gives the node to the
the account admin (mode 0660): the shared account cannot open it, admin still can.
The devices that are plugged in get a
"change" event, so the rule applies to them at once. A program that had the
device open before keeps its open file, whatever happens to the node (also
through the kernel's USB authorization, which keeps the device's number):
so the programs of the shared account that have the node open are ended
(SIGTERM; for Files that is gvfs's own process for this one device, and the
device disappears from Files as if it had been unplugged). Lifting the block
removes the rule; a "change" event gives the devices that are plugged in
their ACL back, and the node gets udev's default owner and mode again
(root:root, 0664; udev leaves what an earlier rule set).
"""

import os
import signal
import subprocess

from gi.repository import Gio, GLib

STORAGE_RULE = "/run/polkit-1/rules.d/05-goldfish-classroom-storage.rules"
# After 70-uaccess.rules (sets the tag), before 73-seat-late.rules (sets the ACL).
MEDIA_RULE = "/run/udev/rules.d/72-goldfish-classroom-media.rules"
UDISKS = "org.freedesktop.UDisks2"
USB_DEVICES = "/sys/bus/usb/devices"
MEDIA_PROPERTIES = ("ID_PTP_MTP", "ID_GPHOTO2", "ID_MEDIA_PLAYER", "ID_MTP_DEVICE")

STORAGE_RULE_TEXT = """// Goldfish OS, classroom management: removable storage is blocked for the
// shared account ("USB-Sticks gesperrt"). Written by goldfish-classroomd
// (goldfish_classroom_devices.py), below /run only: a restart lifts it.
// (Plain ECMAScript 5, as polkit's JavaScript engine needs.)
polkit.addRule(function(action, subject) {
    if (subject.user != "%s" || action.id.indexOf("org.freedesktop.udisks2.") != 0) {
        return polkit.Result.NOT_HANDLED;
    }
    if (action.id.indexOf("org.freedesktop.udisks2.eject-media") == 0 ||
        action.id.indexOf("org.freedesktop.udisks2.power-off-drive") == 0) {
        return polkit.Result.NOT_HANDLED;
    }
    if (action.lookup("drive.removable") == "true") {
        return polkit.Result.NO;
    }
    return polkit.Result.NOT_HANDLED;
});
"""

MEDIA_RULE_TEXT = """# Goldfish OS, classroom management: media devices (MTP, PTP) are blocked
# ("Mediengeraete gesperrt"). Written by goldfish-classroomd
# (goldfish_classroom_devices.py), below /run only: a restart lifts it.
# Takes back what 70-uaccess.rules gives the person at the screen.
ACTION=="remove", GOTO="goldfish_classroom_media_end"
SUBSYSTEM!="usb", GOTO="goldfish_classroom_media_end"
ENV{MAJOR}=="", GOTO="goldfish_classroom_media_end"
ENV{ID_PTP_MTP}=="1", GOTO="goldfish_classroom_media_block"
ENV{ID_GPHOTO2}=="?*", GOTO="goldfish_classroom_media_block"
ENV{ID_MEDIA_PLAYER}=="?*", GOTO="goldfish_classroom_media_block"
ENV{ID_MTP_DEVICE}=="?*", GOTO="goldfish_classroom_media_block"
GOTO="goldfish_classroom_media_end"
LABEL="goldfish_classroom_media_block"
TAG-="uaccess", OWNER="admin", GROUP="root", MODE="0660", ENV{GOLDFISH_CLASSROOM_MEDIA_BLOCKED}="1", RUN+="/usr/bin/setfacl -b $devnode"
LABEL="goldfish_classroom_media_end"
"""


def log(text):
    print(text, flush=True)


def run(*command, timeout=30):
    """Runs COMMAND; its result, or None if it could not run."""
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as error:
        log(f"{' '.join(command)}: {error}")
        return None


def write_rule(path, text):
    """Writes the rule file in one step (the directory is watched)."""
    os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
    temporary = f"{path}.tmp"
    with open(temporary, "w", encoding="utf-8") as file:
        file.write(text)
    os.chmod(temporary, 0o644)
    os.replace(temporary, path)


def remove_rule(path):
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


# --- Removable storage ---------------------------------------------------------------


def storage_blocked():
    return os.path.exists(STORAGE_RULE)


def udisks_call(connection, path, interface, method, parameters, reply=None, timeout=30000):
    return connection.call_sync(UDISKS, path, interface, method, parameters, reply, Gio.DBusCallFlags.NONE,
                                timeout, None)


def unmount_removable(connection, user):
    """Unmounts what USER has mounted from removable drives and locks the
    encrypted devices below; returns how many file systems were unmounted.
    A file system in use is unmounted all the same ("force")."""
    try:
        objects = udisks_call(connection, "/org/freedesktop/UDisks2", "org.freedesktop.DBus.ObjectManager",
                              "GetManagedObjects", None, GLib.VariantType("(a{oa{sa{sv}}})")).unpack()[0]
    except GLib.Error as error:
        log(f"udisks2 does not answer: {error.message}")
        return 0
    home = f"/run/media/{user}/"

    def removable(path):
        block = objects.get(path, {}).get(f"{UDISKS}.Block", {})
        backing = block.get("CryptoBackingDevice", "/")
        if backing != "/":
            return removable(backing)
        return bool(objects.get(block.get("Drive", "/"), {}).get(f"{UDISKS}.Drive", {}).get("Removable"))

    count = 0
    for path, interfaces in objects.items():
        filesystem = interfaces.get(f"{UDISKS}.Filesystem")
        if not filesystem or not removable(path):
            continue
        points = [bytes(point).rstrip(b"\0").decode("utf-8", "replace") for point in filesystem.get("MountPoints", [])]
        if not any(point.startswith(home) for point in points):
            continue
        for options in ({}, {"force": GLib.Variant("b", True)}):
            try:
                udisks_call(connection, path, f"{UDISKS}.Filesystem", "Unmount", GLib.Variant("(a{sv})", (options,)))
                count += 1
                break
            except GLib.Error as error:
                log(f"unmounting {points[0]}{' (forced)' if options else ''}: {error.message}")
        backing = interfaces.get(f"{UDISKS}.Block", {}).get("CryptoBackingDevice", "/")
        if backing != "/":
            try:
                udisks_call(connection, backing, f"{UDISKS}.Encrypted", "Lock", GLib.Variant("(a{sv})", ({},)))
            except GLib.Error as error:
                log(f"locking the encrypted device of {points[0]}: {error.message}")
    return count


def block_storage(connection, user, on):
    """Writes or removes the polkit rule; returns whether the block is on."""
    try:
        if on:
            write_rule(STORAGE_RULE, STORAGE_RULE_TEXT % user)
        else:
            remove_rule(STORAGE_RULE)
    except OSError as error:
        log(f"{STORAGE_RULE}: {error}")
    if on and storage_blocked():
        count = unmount_removable(connection, user)
        log(f"removable storage blocked: {count} file system(s) unmounted")
    return storage_blocked()


# --- Media devices ---------------------------------------------------------------------


def media_blocked():
    return os.path.exists(MEDIA_RULE)


def media_devices():
    """The device nodes of the USB devices that are media devices (udev's
    properties, as the rule reads them)."""
    found = []
    try:
        names = sorted(os.listdir(USB_DEVICES))
    except OSError:
        return found
    for name in names:
        if ":" in name or name.startswith("usb"):
            continue   # an interface, or a root hub
        result = run("udevadm", "info", "--query=property", f"--path={os.path.join(USB_DEVICES, name)}")
        if result is None or result.returncode != 0:
            continue
        properties = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        if any(properties.get(key) for key in MEDIA_PROPERTIES) and properties.get("DEVNAME"):
            found.append(properties["DEVNAME"])
    return found


def end_holders(nodes, uid):
    """Ends the processes of UID that have one of the device NODES open;
    returns how many."""
    ended = 0
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            if os.stat(f"/proc/{entry}").st_uid != uid:
                continue
            links = {os.readlink(f"/proc/{entry}/fd/{fd}") for fd in os.listdir(f"/proc/{entry}/fd")}
            if links.intersection(nodes):
                os.kill(int(entry), signal.SIGTERM)
                ended += 1
        except OSError:
            continue   # the process ended meanwhile
    return ended


def block_media(uid, on):
    """Writes or removes the udev rule and applies it to the devices that
    are plugged in; with the block, ends the programs of UID (the shared
    account) that have one open. Returns whether the block is on. Takes a
    moment (run in a thread)."""
    try:
        if on:
            write_rule(MEDIA_RULE, MEDIA_RULE_TEXT)
        else:
            remove_rule(MEDIA_RULE)
    except OSError as error:
        log(f"{MEDIA_RULE}: {error}")
    result = run("udevadm", "control", "--reload")
    if result is not None and result.returncode != 0:
        log(f"udevadm control --reload: {result.stderr.strip()}")
    nodes = media_devices()
    for node in nodes:
        run("udevadm", "trigger", "--action=change", "--settle", f"--name-match={node}")
    if on and media_blocked():
        ended = end_holders(nodes, uid) if uid is not None else 0
        log(f"media devices blocked: {len(nodes)} device(s) plugged in, {ended} program(s) ended")
    elif not on:
        for node in nodes:
            try:
                os.chown(node, 0, 0)
                os.chmod(node, 0o664)   # udev's default for USB device nodes (50-udev-default.rules)
            except OSError as error:
                log(f"{node}: {error}")
        log(f"media devices not blocked: {len(nodes)} device(s) plugged in")
    return media_blocked()
