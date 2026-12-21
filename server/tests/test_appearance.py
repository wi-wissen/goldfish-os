"""Tests of the one check of the values of "Darstellung"
(system/usr/lib/goldfish/goldfish_appearance.py): the file .goldfish.json
on the person's own drive is hostile input.

    python3 -m unittest discover -s server/tests
"""

import json
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(REPO, "system", "usr", "lib", "goldfish")]
import goldfish_appearance as looks  # noqa: E402

IDS = {"beach", "elephant"}


class Parse(unittest.TestCase):
    def test_valid(self):
        data = json.dumps({"style": "dark", "accent": "teal", "wallpaper": "beach",
                           "mouse_speed": 0.25, "touchpad_speed": -1}).encode()
        self.assertEqual(looks.parse(data, IDS), {"style": "dark", "accent": "teal", "wallpaper": "beach",
                                                  "mouse_speed": 0.25, "touchpad_speed": -1.0})
        self.assertEqual(looks.parse(b'{"wallpaper": "school"}', IDS), {"wallpaper": "school"})

    def test_each_key_on_its_own(self):
        data = json.dumps({"style": "blue", "accent": "green", "wallpaper": "/etc/passwd",
                           "mouse_speed": "0.2", "touchpad_speed": True, "font": "big"}).encode()
        self.assertEqual(looks.parse(data, IDS), {"accent": "green"})

    def test_wallpaper_only_an_id(self):
        for bad in ("../beach", "/usr/share/backgrounds/goldfish/beach.jpg", "file:///etc/passwd",
                    "https://example.org/x.jpg", "beach.jpg", "smb://srv/x", "", None, 3, ["beach"]):
            self.assertEqual(looks.parse(json.dumps({"wallpaper": bad}).encode(), IDS), {}, bad)

    def test_layout_one_of_the_two(self):
        self.assertEqual(looks.parse(b'{"layout": "dock"}', IDS), {"layout": "dock"})
        self.assertEqual(looks.parse(b'{"layout": "taskbar"}', IDS), {"layout": "taskbar"})
        for bad in ("Dock", "classic", "", None, 1, ["dock"], {"dock": True}):
            self.assertEqual(looks.parse(json.dumps({"layout": bad}).encode(), IDS), {}, bad)

    def test_speeds_clamped(self):
        self.assertEqual(looks.parse(b'{"mouse_speed": 7, "touchpad_speed": -1e300}', IDS),
                         {"mouse_speed": 1.0, "touchpad_speed": -1.0})
        self.assertEqual(looks.parse(b'{"mouse_speed": NaN}', IDS), {})
        self.assertEqual(looks.parse(b'{"mouse_speed": Infinity}', IDS), {})

    def test_not_an_object_or_not_json(self):
        for data in (b"", b"[]", b'"dark"', b"null", b"\xff\xfe{", b"{style: dark}", b'{"style": "dark"} x',
                     b'{"style": "dark", "style": "light"}', b"[" * 100000, "{}".encode("utf-16")):
            self.assertEqual(looks.parse(data, IDS), {}, data[:20])

    def test_too_large(self):
        data = json.dumps({"style": "dark", "x": "a" * looks.FILE_LIMIT}).encode()
        self.assertEqual(looks.parse(data, IDS), {})

    def test_dump_round_trip(self):
        values = {"accent": "red", "wallpaper": "elephant", "mouse_speed": -0.5}
        data = looks.dump(values)
        self.assertLessEqual(len(data), looks.FILE_LIMIT)
        self.assertEqual(looks.parse(data, IDS), values)


class Wallpaper(unittest.TestCase):
    def test_file_of_an_id_only(self):
        with tempfile.TemporaryDirectory() as directory:
            with open(os.path.join(directory, "beach.jpg"), "wb") as f:
                f.write(b"x")
            with open(os.path.join(directory, "wallpapers.json"), "w", encoding="utf-8") as f:
                json.dump([{"id": "beach", "file": "beach.jpg", "thumbnail": "t.jpg"},
                           {"id": "evil", "file": "../../etc/passwd", "thumbnail": "t.jpg"}], f)
            self.assertEqual(looks.wallpaper_file("beach", directory), os.path.join(directory, "beach.jpg"))
            self.assertIsNone(looks.wallpaper_file("evil", directory))
            self.assertIsNone(looks.wallpaper_file("school", directory))
            self.assertIsNone(looks.wallpaper_file("/etc/passwd", directory))


if __name__ == "__main__":
    unittest.main()
