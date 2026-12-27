#!/usr/bin/python3
"""What the app Klassenraum does with the lock and the blocks of a device that was away: lifted meanwhile, set by a
colleague, restarted. The real RoomControls with made-up devices; no GTK, no network.

    classroom/tests/lifted-test.py
"""

import os
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), os.path.join(HERE, "../../system/usr/lib/goldfish")]
gi = types.ModuleType("gi")
gi.require_version = lambda *_: None
gi.repository = mock.MagicMock()
sys.modules.update({"gi": gi, "gi.repository": gi.repository})

import goldfish_classroom as gc  # noqa: E402
import goldfish_classroom_room as room  # noqa: E402


class Device:
    """A device as the app sees it, and what it was told."""

    def __init__(self, name):
        self.name, self.seat, self.connection = name, "07", "connected"
        self.locked = self.fresh = False
        self.connected_at = 0.0
        self.want, self.told, self.sign, self.webfilter_closed, self.tile = {}, [], "", 0, None
        for key in room.BLOCK_KEYS:
            setattr(self, key, False)
        self.want_kiosk, self.kiosk, self.kiosk_addresses, self.kiosk_set, self.kiosk_home = None, [], [], "", False
        self.kiosk_apps, self.kiosk_offers = {}, gc.kiosk_offers(None)
        self.incomplete = gc.incomplete(None)

    def offers(self, _feature):
        return True


class Lifted(unittest.TestCase):
    def setUp(self):
        self.device = Device("r204-07")
        self.controls = self.started()

    def started(self):
        """The app, just started."""
        window = mock.MagicMock()
        window.room, window.devices = "r204", {self.device.name: self.device}
        window.link.command = lambda device, message: device.told.append(message)
        controls = room.RoomControls(window)
        controls.sync_switches = controls.toast = lambda *_, **__: None
        return controls

    def comes(self, **state):
        """Connected (again): the first state, as goldfish-classroom handles it."""
        self.device.connection, self.device.told = "connected", []
        self.controls.on_connected(self.device)
        self.says(**state)
        return self.device.told

    def says(self, **state):
        self.device.locked = state.get("locked", False)
        self.controls.on_state(self.device, state)

    def goes(self):
        self.device.connection = "asleep"

    def test_lifted_for_the_room_while_asleep(self):
        self.controls.set_room("locked", True)
        self.controls.set_room("internet", True)
        self.says(locked=True, internet=True)
        self.goes()
        self.controls.set_room("locked", False)
        self.controls.set_room("internet", False)
        self.assertEqual(self.comes(locked=True, internet=True), [{"cmd": "unlock"}, {"cmd": "internet", "on": False}])

    def test_lifted_for_one_device_while_asleep(self):
        self.controls.lock([self.device], True)
        self.says(locked=True)
        self.goes()
        self.controls.lock([self.device], False)
        self.assertEqual(self.comes(locked=True), [{"cmd": "unlock"}])

    MATHS = {"kiosk": ["org.example.maths"], "kiosk_apps": [{"package": "org.example.maths", "name": "Maths"}]}

    def test_a_lock_set_while_asleep_wins_over_a_colleagues_lifting(self):
        self.says(locked=True)
        self.goes()
        self.controls.set_room("locked", True)
        self.assertEqual(self.comes(locked=True), [])
        self.says(locked=False)   # the colleague's app came a moment later
        self.assertEqual(self.device.told, [{"cmd": "lock"}])
        self.says(locked=True)
        self.says(locked=False)   # and now somebody means it
        self.assertEqual(self.device.told, [{"cmd": "lock"}])

    def test_unlocked_by_hand_a_little_later_stays_unlocked(self):
        self.says(locked=True)
        self.goes()
        self.controls.set_room("locked", True)
        self.comes(locked=True)
        self.device.connected_at -= room.INSIST_SECONDS + 1
        self.says(locked=False)
        self.assertEqual(self.device.told, [])

    def test_restriction_ended_while_asleep(self):
        self.says(**self.MATHS)
        self.goes()
        self.controls.kiosk([self.device], None, 0, True)
        self.assertEqual(self.comes(**self.MATHS), [{"cmd": "kiosk", "packages": []}])
        self.says()
        self.goes()
        self.assertEqual(self.comes(**self.MATHS), [])   # a colleague's

    def test_a_colleagues_lock_stays(self):
        self.controls.set_room("locked", True)
        self.says(locked=True)
        self.controls.set_room("locked", False)
        self.says(locked=False)
        self.goes()
        self.assertEqual(self.comes(locked=True), [])

    def test_an_app_that_has_just_started_lifts_nothing(self):
        self.controls = self.started()
        self.assertEqual(self.comes(locked=True, internet=True), [])

    def test_a_restart_is_no_way_out(self):
        self.controls.set_room("locked", True)
        self.says(locked=True)
        self.goes()
        self.assertEqual(self.comes(locked=False), [{"cmd": "lock"}])

    def test_locked_again_while_asleep(self):
        self.controls.set_room("locked", True)
        self.says(locked=True)
        self.goes()
        self.controls.set_room("locked", False)
        self.controls.set_room("locked", True)
        self.assertEqual(self.comes(locked=True), [])


if __name__ == "__main__":
    unittest.main()
