#!/usr/bin/python3
"""Unit tests of the on-screen notice before a restart or switch-off by the
school server (notify_user in classroom/goldfish_classroom_controls.py),
without a VM: a stand-in notify-send fails like a GNOME Shell that does not
own org.freedesktop.Notifications yet, then accepts.

    python3 -m unittest classroom/tests/test_notice.py   (or pytest)

The VM test does the rest (.github/test-vm/server-s5-test.sh, S5 check 7).
"""

import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(REPO, "classroom"), os.path.join(REPO, "system/usr/lib/goldfish")]
try:
    import gi  # noqa: F401
    from gi.repository import Gio, GLib  # noqa: F401
except (ImportError, ValueError):
    gi = types.ModuleType("gi")
    gi.repository = types.ModuleType("gi.repository")
    gi.repository.Gio = gi.repository.GLib = mock.MagicMock()
    sys.modules.update({"gi": gi, "gi.repository": gi.repository})
import goldfish_classroom_controls as controls  # noqa: E402

NOT_ACTIVATABLE = "Error: The name is not activatable"


class Clock:
    """Time that only moves when the code sleeps."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeNotifySend:
    def __init__(self, failures, clock):
        self.failures, self.calls, self.delivered, self.clock = failures, 0, 0, clock

    def __call__(self, command, **_):
        self.calls += 1
        if self.calls <= self.failures:
            return subprocess.CompletedProcess(command, 1, "", NOT_ACTIVATABLE)
        self.delivered += 1
        return subprocess.CompletedProcess(command, 0, "", "")


class NotifyUser(unittest.TestCase):
    def run_notice(self, failures):
        clock, logged = Clock(), []
        fake = FakeNotifySend(failures, clock)
        with mock.patch.object(controls.subprocess, "run", fake), \
                mock.patch.object(controls.time, "monotonic", clock.monotonic), \
                mock.patch.object(controls.time, "sleep", clock.sleep), \
                mock.patch.object(controls, "log", logged.append):
            controls.notify_user("schule", 1000, "Title", "Body")
        return fake, clock, logged

    def test_delivered_at_once(self):
        fake, clock, _ = self.run_notice(0)
        self.assertEqual((fake.calls, fake.delivered, clock.now), (1, 1, 0))

    def test_retried_until_accepted_and_delivered_once(self):
        fake, clock, logged = self.run_notice(5)
        self.assertEqual((fake.calls, fake.delivered), (6, 1))
        self.assertEqual(clock.now, 5)
        self.assertTrue(logged[-1].startswith("notice shown to schule"))

    def test_gives_up_after_the_retry_time(self):
        fake, clock, logged = self.run_notice(10 ** 6)
        self.assertEqual(fake.delivered, 0)
        self.assertGreaterEqual(clock.now, controls.NOTICE_RETRY_SECONDS)
        self.assertLessEqual(clock.now, controls.NOTICE_RETRY_SECONDS + 1)
        self.assertLess(controls.NOTICE_RETRY_SECONDS, controls.NOTICE_SECONDS)
        self.assertIn("not activatable", logged[-1])


class PowerTimer(unittest.TestCase):
    def test_timer_is_scheduled_before_the_notice(self):
        path = os.path.join(REPO, "classroom", "goldfish-classroom-powerd")
        loader = importlib.machinery.SourceFileLoader("powerd", path)
        powerd = importlib.util.module_from_spec(importlib.util.spec_from_loader("powerd", loader))
        loader.exec_module(powerd)
        order = []

        def run(command, **_):
            order.append(command[0])
            return subprocess.CompletedProcess(command, 3 if command[0] == "systemctl" else 0, "", "")
        with mock.patch.object(powerd.subprocess, "run", run), \
                mock.patch.object(powerd.controls, "notify_sessions", lambda *a: order.append("notice")):
            powerd.power("poweroff")
        self.assertEqual(order, ["systemctl", "systemd-run", "notice"])


if __name__ == "__main__":
    unittest.main()
