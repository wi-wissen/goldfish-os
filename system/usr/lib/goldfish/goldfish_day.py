"""When a device goes on with a session of an earlier day, and when it is
restarted instead (goldfish-day), if the school has
switched that on ("daily_restart" in desktop.json or device.json; off otherwise). Only the decision, without reading
anything from the system, so that it can be tested by itself
(.github/test-vm/test-day-logic.py).

The shared account is reset at every boot and when it signs out. Somebody
who just leaves does neither. So "the session of an earlier day" is: the device was started on an earlier day and somebody
has used it since. The start is not remembered as a time: a laptop with an
empty clock battery starts in some other year and is set right by the
network later. It is counted back from now by the time that has really
passed (CLOCK_BOOTTIME, which goes on while the device sleeps).

The GNOME Shell extension goldfish-day decides by the same rule
(is_old()) whether to take its cover away after the device has slept; keep
them alike.
"""

import time
from dataclasses import dataclass

# Without a clock that the network has confirmed since the start, midnight may
# be anywhere: then only after this time.
UNSURE_SECONDS = 12 * 3600
# Nobody is at the device after so long without a key or the pointer, unless a
# program keeps the screen on (a film, a presentation) or wants no restart
# (Files while it copies) ...
IDLE_SECONDS = 30 * 60
# ... and in any case after so long.
IDLE_LIMIT_SECONDS = 4 * 3600
# After midnight the devices restart spread over this time: a whole
# trolley would otherwise do it in the same second.
SPREAD_SECONDS = 30 * 60


@dataclass
class Device:
    """What goldfish-day knows about the device."""

    now: float                    # seconds since 1970, by the clock
    uptime: float                 # since the start, with the time asleep
    clock: bool                   # the network has confirmed the clock since the start
    wanted: bool                  # "daily_restart" of the school or the device
    used: bool                    # a key or the pointer since the start
    woke: bool = False            # it has just woken up
    busy: str = ""                # an update or the first set-up is running
    other: bool = False           # somebody else, such as admin, is signed in
    idle: float | None = None     # seconds without input; None: nobody is signed in
    kept: bool = False            # a program keeps the screen on or wants no restart
    closed: bool = False          # the lid is closed and no other screen is connected
    spread: float = 0             # this device's part of the spread, 0 to 1


def day(seconds):
    return time.localtime(seconds)[:3]


def is_old(now, uptime, clock):
    """Whether the device was started on an earlier day."""
    return day(now - uptime) < day(now) and (clock or uptime >= UNSURE_SECONDS)


def reason_to_wait(device):
    """Why the device is not restarted now, or "" if it is."""
    if not device.wanted:
        return "not switched on"
    if day(device.now - device.uptime) >= day(device.now):
        return "started today"
    if not is_old(device.now, device.uptime, device.clock):
        return "the clock is not confirmed"
    if not device.used:
        return "not used since the start"
    if device.busy:
        return f"{device.busy} is running"
    if device.other:
        return "somebody else is signed in"
    if device.woke:
        return ""
    if device.idle is not None and not (device.closed and not device.kept):
        if device.idle < IDLE_SECONDS:
            return "in use"
        if device.kept and device.idle < IDLE_LIMIT_SECONDS:
            return "a program keeps it awake"
    hour, minute, second = time.localtime(device.now)[3:6]
    if hour * 3600 + minute * 60 + second < device.spread * SPREAD_SECONDS:
        return "its turn after midnight comes later"
    return ""
