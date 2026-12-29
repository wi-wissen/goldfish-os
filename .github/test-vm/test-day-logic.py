#!/usr/bin/env python3
"""When a device with a session of an earlier day is restarted
(system/usr/lib/goldfish/goldfish_day.py), without a device:

    python3 .github/test-vm/test-day-logic.py
"""

import os
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../system/usr/lib/goldfish"))
import goldfish_config as config  # noqa: E402
import goldfish_day as rules  # noqa: E402

HOUR = 3600


def at(text):
    return time.mktime(time.strptime(text, "%Y-%m-%d %H:%M"))


def reason(now, started, **known):
    """Of a device that nobody has touched for an hour, unless KNOWN says otherwise."""
    device = {"wanted": True, "clock": True, "used": True, "idle": HOUR, **known}
    return rules.reason_to_wait(rules.Device(now=at(now), uptime=at(now) - at(started), **device))


class Day(unittest.TestCase):
    def setUp(self):
        os.environ["TZ"] = "Europe/Berlin"
        time.tzset()

    def test_today(self):
        self.assertEqual(reason("2027-01-11 15:00", "2027-01-11 07:30"), "started today")
        self.assertEqual(reason("2027-01-11 23:59", "2027-01-11 00:01", idle=9 * HOUR), "started today")
        self.assertEqual(reason("2027-01-11 12:00", "2027-01-11 07:30", woke=True), "started today")

    def test_only_if_switched_on(self):
        for more in ({}, {"woke": True}, {"idle": 9 * HOUR}, {"closed": True}):
            self.assertEqual(reason("2027-01-12 07:30", "2027-01-08 07:30", wanted=False, **more), "not switched on")

    def test_school_and_device(self):
        for school, own, server, wanted in ((None, None, False, False), ("on", None, False, True), ("off", None, False, False),
                                            ("on", "off", False, False), ("off", "on", False, True), (None, "on", False, True),
                                            ("on", None, True, False), ("on", "on", True, True)):
            with self.subTest(school=school, own=own, server=server), tempfile.TemporaryDirectory() as directory:
                device = {"version": 1, "room": "r1", "number": "1", "server": server, **({"daily_restart": own} if own else {})}
                desktop = {"version": 1, **({"daily_restart": school} if school else {})}
                config.check_data("device", device, directory)
                config.check_data("desktop", desktop, directory)
                config.write_file(directory + "/device.json", device)
                config.write_file(directory + "/desktop.json", desktop)
                self.assertEqual(config.device_daily_restart(directory), wanted)

    def test_after_midnight(self):
        self.assertEqual(reason("2027-01-12 00:01", "2027-01-11 07:30"), "")
        self.assertEqual(reason("2027-01-01 00:01", "2026-12-31 07:30"), "")
        self.assertEqual(reason("2027-01-12 07:30", "2027-01-08 07:30", idle=None), "")       # only the login screen

    def test_no_restart_without_need(self):
        self.assertEqual(reason("2027-01-12 00:01", "2027-01-11 23:50", used=False), "not used since the start")
        # The start after a restart is of today: no loop.
        self.assertEqual(reason("2027-01-12 00:03", "2027-01-12 00:01"), "started today")

    def test_somebody_is_there(self):
        self.assertEqual(reason("2027-01-12 00:10", "2027-01-11 20:00", idle=60), "in use")
        self.assertEqual(reason("2027-01-12 00:40", "2027-01-11 20:00", idle=31 * 60), "")
        self.assertEqual(reason("2027-01-12 01:00", "2027-01-11 20:00", kept=True), "a program keeps it awake")
        self.assertEqual(reason("2027-01-12 04:30", "2027-01-11 20:00", kept=True, idle=4 * HOUR), "")   # not for ever
        self.assertEqual(reason("2027-01-12 04:30", "2027-01-11 20:00", other=True, idle=9 * HOUR), "somebody else is signed in")

    def test_closed(self):
        self.assertEqual(reason("2027-01-12 00:10", "2027-01-11 20:00", idle=60, closed=True), "")
        self.assertEqual(reason("2027-01-12 00:10", "2027-01-11 20:00", idle=60, closed=True, kept=True), "in use")

    def test_updates_are_waited_for(self):
        self.assertEqual(reason("2027-01-12 09:00", "2027-01-11 08:00", idle=9 * HOUR, busy="an update"), "an update is running")
        self.assertEqual(reason("2027-01-12 09:00", "2027-01-11 08:00", woke=True, busy="an update"), "an update is running")

    def test_slept_over_midnight(self):
        self.assertEqual(reason("2027-01-12 07:30", "2027-01-11 07:30", woke=True, idle=0), "")
        self.assertEqual(reason("2027-01-12 00:05", "2027-01-11 07:30", woke=True, idle=0, spread=1), "")

    def test_clock_that_is_not_confirmed(self):
        # The battery of the clock is empty, midnight falls into the lesson.
        self.assertEqual(reason("2027-01-12 00:05", "2027-01-11 23:30", clock=False, woke=True), "the clock is not confirmed")
        self.assertEqual(reason("2027-01-12 08:00", "2027-01-11 19:00", clock=False, woke=True), "")

    def test_clock_set_right_while_running(self):
        # Started in 2015 by its clock, then the network says 2027: 20 minutes have passed, not twelve years.
        now = at("2027-01-11 08:20")
        device = rules.Device(now=now, uptime=20 * 60, clock=True, wanted=True, used=True, idle=HOUR, woke=True)
        self.assertEqual(rules.reason_to_wait(device), "started today")
        # Set back over midnight.
        device = rules.Device(now=at("2027-01-11 23:50"), uptime=20 * 60, clock=True, wanted=True, used=True, idle=HOUR)
        self.assertEqual(rules.reason_to_wait(device), "started today")

    def test_spread(self):
        self.assertEqual(reason("2027-01-12 00:10", "2027-01-11 08:00", spread=0.5), "its turn after midnight comes later")
        self.assertEqual(reason("2027-01-12 00:16", "2027-01-11 08:00", spread=0.5), "")

    def test_summer_time(self):
        self.assertEqual(reason("2027-03-28 03:30", "2027-03-28 00:30"), "started today")
        self.assertEqual(reason("2027-10-31 02:30", "2027-10-30 23:00"), "")


if __name__ == "__main__":
    unittest.main()
