#!/usr/bin/python3
"""The versions a tablet reports (goldfish_tablets), without a VM:

    python3 -m unittest server/tests/test_tablets.py
"""

import os
import sys
import unittest
from datetime import date
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(REPO, part) for part in ("server", "system/usr/lib/goldfish")]
import goldfish_server as gs  # noqa: E402
import goldfish_tablets as gt  # noqa: E402

TODAY = date(2027, 1, 1)
REPORT = {"image_state": "current", "android_version": "14", "android_patch": "2026-11-05", "android_state": "waiting",
          "android_waiting_since": "2026-12-20", "android_support_end": "2027-03-01"}
GUPPY = {"image_version": "Guppy 0.3.0"}


class TabletTest(unittest.TestCase):
    def setUp(self):
        language = mock.patch.dict(os.environ, {"LANGUAGE": "de"})
        language.start()
        self.addCleanup(language.stop)

    def test_clean(self):
        self.assertEqual(gt.clean({**GUPPY, **REPORT, "more": "x"}, TODAY), REPORT)
        for value in (None, [], "Guppy 1", {}, REPORT, {**REPORT, "image_version": "2026.12.22.1"}, {**REPORT, "image_version": ["Guppy 1"]}):
            self.assertEqual(gt.clean(value, TODAY), {})
        for key, wrong in (
                ("image_state", ("", "Current", "failed", 1, ["current"], {}, None)),
                ("android_version", ("", "0", "014", "14\n", "141", "14.1.1.1", "VanillaIceCream", "14 <b>", 14, None, "１４")),
                ("android_patch", ("", "2026-13-01", "2026-11-5", "2026-11-05T00:00", "20261105", "2008-01-01", "2027-06-01",
                                   "２026-11-05", 20261105, None)),
                ("android_state", ("", "loading", True, None, ["waiting"])),
                ("android_waiting_since", ("", "2026-02-30", "2027-01-03", "1970-01-01", 5, None)),
                ("android_support_end", ("", "soon", "9999-12-31", "0001-01-01", False, None))):
            for value in wrong:
                found = gt.clean({**GUPPY, **REPORT, key: value}, TODAY)
                self.assertNotIn(key, found, (key, value))
                self.assertEqual(len(found), len(REPORT) - 1 - (key == "android_state"), (key, value))
        self.assertNotIn("android_waiting_since", gt.clean({**GUPPY, **REPORT, "android_state": "current"}, TODAY))
        self.assertIn("android_waiting_since", gt.clean({**GUPPY, **REPORT, "android_state": "installing"}, TODAY))

    def test_inventory(self):
        old = {"name": "r12-04", "image_version": "Guppy 0.2.0", "updates": "stable"}
        self.assertEqual(set(gs.clean_inventory(old)), set(gs.INVENTORY_KEYS))       # as before
        laptop = gs.clean_inventory({**old, **REPORT, "image_version": "2026.12.22.1"})
        self.assertEqual(set(laptop), set(gs.INVENTORY_KEYS))
        with mock.patch.object(gt, "date", mock.Mock(wraps=date, today=lambda: TODAY)):
            new = gs.clean_inventory({**old, **REPORT})
            self.assertEqual(gs.clean_inventory(new), new)                           # it is checked again when it is read
        self.assertEqual({key: new.get(key) for key in gt.KEYS}, REPORT)
        head, first, second = gs.csv_text([new, laptop]).splitlines()
        self.assertTrue(head.startswith("name;room;number;mac_wired;mac_wireless;serial;date;image_version;last_seen;"))
        self.assertTrue(head.endswith(";updates;" + ";".join(gt.KEYS)))
        self.assertTrue(first.endswith(";stable;current;14;2026-11-05;waiting;2026-12-20;2027-03-01"))
        self.assertTrue(second.endswith(";stable;;;;;;"))

    def test_lines(self):
        def told(**more):
            return gt.lines({**GUPPY, **REPORT, **more})
        self.assertEqual(told(), [("Guppy", "0.3.0 · aktuell"), ("Android", "14 · Update wartet seit 20.12.2026")])
        self.assertEqual(told(image_state="loading", android_waiting_since=""),
                         [("Guppy", "0.3.0 · Update wird geladen"), ("Android", "14 · Update wartet")])
        self.assertEqual(told(image_state="", android_state="installing"), [("Guppy", "0.3.0"), ("Android", "14 · Update angestoßen")])
        self.assertEqual(told(android_state="current")[1], ("Android", "14 · kein Update gemeldet"))
        self.assertEqual(gt.lines(GUPPY), [])
        self.assertEqual(gt.lines({**REPORT, "image_version": "2026.12.22.1"}), [])
        with mock.patch.dict(os.environ, {"LANGUAGE": "en"}):
            self.assertEqual(told()[1], ("Android", "14 · update waiting since 2026-12-20"))

    def test_warnings(self):
        def told(**more):
            return gt.warnings({**GUPPY, **REPORT, **more}, TODAY)
        self.assertEqual(told(), [])
        self.assertEqual(told(android_support_end="2027-01-01"), [])                 # the last day itself still counts
        self.assertEqual(told(android_support_end="2026-12-31"),
                         ["Android 14 bekommt seit dem 31.12.2026 keine Sicherheitsupdates mehr (Quelle: endoflife.date)."])
        self.assertEqual(told(android_support_end=""), [])
        self.assertEqual(told(android_patch="2026-07-05"), [])                       # 180 days
        self.assertEqual(told(android_patch="2026-07-04"), ["Der Sicherheitsstand ist vom 04.07.2026, älter als 180 Tage."])
        self.assertEqual(len(told(android_support_end="2026-12-31", android_patch="2025-01-05")), 2)
        self.assertEqual(gt.warnings({"image_version": "2026.12.22.1"}, TODAY), [])


if __name__ == "__main__":
    unittest.main()
