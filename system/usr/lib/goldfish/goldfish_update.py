"""Update channels of Goldfish OS: which tag of the image a device follows.

A channel is one of

    "stable"         the tag :latest (the build workflow's "Release as
                     stable" moves :stable and :latest to a tested image)
    "testing"        the tag :testing (every build on main that passed the
                     VM test)
    "YYYY.MM.DD.N"   a fixed version: the version tag of one build, which
                     never moves, so the device stays on that version

Where a device's channel comes from, first match wins:

    1. the device is the school server: the school's channel and the
       exceptions for rooms it keeps (/var/lib/goldfish-server/settings.json,
       "updates"), for its own room;
    2. the device is paired with a school server: the channel the server
       answered to its last report (server-status.json, "updates"; the
       server picks it by the room of the device);
    3. otherwise "updates" in the device's own device.json; without it
       "stable".

The same image digest moves from :testing to :stable; nothing is rebuilt.
goldfish-update follows the tag with bootc switch when it changes and with
bootc upgrade otherwise (a version tag never moves, so upgrade finds
nothing new there).
"""

import json
import os
import re
import subprocess

from goldfish_config import UPDATE_CHANNELS as CHANNELS, UPDATE_VERSION as VERSION_TAG  # noqa: E402

# The tag each channel follows; a fixed version follows its own tag.
TAGS = {"stable": "latest", "testing": "testing"}
DEFAULT = "stable"
# How many versions Device setup offers for "Feste Version", newest first.
VERSION_LIMIT = 20
# The tag of a build before its VM test (build-image.yml).
BUILD_PREFIX = "build-"

SERVER_SETTINGS = "/var/lib/goldfish-server/settings.json"   # on the school server, world-readable
SERVER_STATUS = "/var/lib/goldfish/server-status.json"       # on a paired device, world-readable
SERVER_ROLES = "/var/lib/goldfish/server-roles.json"         # this device's roles, world-readable
SCHOOL_ENV = "/usr/share/goldfish/school.env"
# Machine-local, for the VM tests: a registry and repository that replace
# IMAGE of school.env on this device (a tag in it is ignored: the channel
# gives the tag).
IMAGE_OVERRIDE = "/etc/goldfish/update-image"


def valid(channel):
    return isinstance(channel, str) and (channel in CHANNELS or bool(VERSION_TAG.match(channel)))


def tag(channel):
    return TAGS.get(channel, channel)


def kind(channel):
    """"stable", "testing" or "fixed"."""
    return channel if channel in CHANNELS else "fixed"


def version_key(version):
    return tuple(int(part) for part in version.split("."))


def older(version, than):
    """Whether an image of VERSION may not follow one of THAN on the same
    channel: it is older, or it does not say what it is although THAN does.
    A suffix ("2026.12.20.1-next", the VM test's) is newer than the plain
    version. Nothing is older than a local build ("dev") or an unknown one."""
    keys = []
    for text in (version, than):
        match = re.fullmatch(r"(\d{4}\.\d{1,2}\.\d{1,2}\.\d+)(-\S+)?", text or "")
        keys.append((version_key(match.group(1)), match.group(2) or "") if match else None)
    if keys[1] is None:
        return False
    return keys[0] is None or keys[0] < keys[1]


def check_policy(policy):
    """The school's channels as the school server keeps them:
    {"updates": CHANNEL, "rooms": {ROOM: CHANNEL, ...}}. Returns a list of
    problems (English); empty if it is valid."""
    problems = []
    if not isinstance(policy, dict):
        return ["the channels must be an object"]
    for key in policy:
        if key not in ("updates", "rooms"):
            problems.append(f"unknown key {key}")
    if "updates" in policy and not valid(policy["updates"]):
        problems.append(f"unknown channel {policy['updates']!r}")
    rooms = policy.get("rooms", {})
    if not isinstance(rooms, dict):
        problems.append("rooms must be an object")
    else:
        for room, channel in rooms.items():
            if not re.match(r"^[a-z0-9]+$", str(room)):
                problems.append(f"room {room!r} may only contain letters a-z and digits")
            if not valid(channel):
                problems.append(f"unknown channel {channel!r} for room {room}")
    return problems


def for_room(policy, room):
    """The channel of a device in ROOM under the school's POLICY."""
    policy = policy if isinstance(policy, dict) else {}
    rooms = policy.get("rooms") if isinstance(policy.get("rooms"), dict) else {}
    channel = rooms.get(str(room or "").strip().lower())
    if valid(channel):
        return channel
    return policy["updates"] if valid(policy.get("updates")) else DEFAULT


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def school_policy():
    """On the school server: the school's channels ({} if none are set)."""
    policy = _read(SERVER_SETTINGS).get("updates")
    return policy if isinstance(policy, dict) else {}


def current(config):
    """{"channel", "source"} of this device; source is "school" (it is the
    school server), "server" (from the paired school server) or "device".
    CONFIG is goldfish_config."""
    return current_from(config.load_applied("device"), config.device_room())


def current_from(device, room):
    """current() for the device.json DEVICE of a device in ROOM."""
    device = device or {}
    if _read(SERVER_ROLES).get("server") is True:
        return {"channel": for_room(school_policy(), room), "source": "school"}
    status = _read(SERVER_STATUS)
    if status.get("kind") == "server" and status.get("fingerprint") and valid(status.get("updates")):
        return {"channel": status["updates"], "source": "server"}
    channel = device.get("updates")
    return {"channel": channel if valid(channel) else DEFAULT, "source": "device"}


def repository():
    """The image this device updates from, without a tag: IMAGE of
    school.env (or the machine-local override)."""
    try:
        with open(IMAGE_OVERRIDE, encoding="utf-8") as f:
            image = "".join(f.read().split())
    except OSError:
        image = ""
    if not image:
        from goldfish_common import read_env_file
        image = read_env_file(SCHOOL_ENV).get("IMAGE", "").strip()
    name, _, last = image.rpartition("/")
    if name and ":" in last:
        image = name + "/" + last.split(":", 1)[0]
    return image.lower()


def reference(channel):
    """The image reference that CHANNEL follows on this device."""
    return f"{repository()}:{tag(channel)}"


def available_versions(image, limit=VERSION_LIMIT, timeout=30):
    """The tested versions of IMAGE in the registry, newest first, at most
    LIMIT. A version counts as tested if both its tag and build-<version>
    are there: a build is pushed as build-<version> and gets its version tag
    only after the VM test (build-image.yml). Version tags without a build
    tag are from before that order and may be untested. Raises OSError or
    subprocess.SubprocessError when the registry cannot be read."""
    process = subprocess.run(["podman", "search", "--list-tags", "--limit", "100000", "--format", "{{.Tag}}",
                              image], capture_output=True, text=True, timeout=timeout)
    if process.returncode != 0:
        raise OSError(process.stderr.strip() or f"podman search: exit status {process.returncode}")
    tags = {line.strip() for line in process.stdout.splitlines()}
    versions = {tag for tag in tags if VERSION_TAG.match(tag) and BUILD_PREFIX + tag in tags}
    return sorted(versions, key=version_key, reverse=True)[:limit]
