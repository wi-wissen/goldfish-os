#!/usr/bin/python3
"""Unit tests of the update channels (system/usr/lib/goldfish/goldfish_update.py),
without a VM:

    python3 -m unittest server/tests/test_update_channel.py

Checks: the school's channels and a room's exception, which channel a
device follows (school server, paired device, device.json), the tag of
each channel, "updates" in device.json, the version list (version tags
only, newest first, bounded), and the image repository with the test
override. The VM tests do the rest (server-channel-test.sh, the step
"fixed version through the cache" of server-cache-test.sh, check 8 of
run-test.sh).
"""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(REPO, "server"), os.path.join(REPO, "system/usr/lib/goldfish")]
import goldfish_config as config  # noqa: E402
import goldfish_update as gu  # noqa: E402


class Policy(unittest.TestCase):
    def test_room_exception_wins(self):
        policy = {"updates": "testing", "rooms": {"r12": "2026.12.20.1"}}
        self.assertEqual(gu.check_policy(policy), [])
        self.assertEqual(gu.for_room(policy, "r12"), "2026.12.20.1")
        self.assertEqual(gu.for_room(policy, " R12 "), "2026.12.20.1")
        self.assertEqual(gu.for_room(policy, "r13"), "testing")
        self.assertEqual(gu.for_room({}, "r13"), "stable")

    def test_wrong_policies(self):
        self.assertTrue(gu.check_policy({"updates": "nightly"}))
        self.assertTrue(gu.check_policy({"updates": "2026.12.20.0"}))
        self.assertTrue(gu.check_policy({"rooms": {"R 1": "stable"}}))
        self.assertTrue(gu.check_policy({"rooms": {"r1": "latest"}}))
        self.assertTrue(gu.check_policy({"other": 1}))
        self.assertTrue(gu.check_policy([]))

    def test_tags(self):
        self.assertEqual(gu.tag("stable"), "latest")
        self.assertEqual(gu.tag("testing"), "testing")
        self.assertEqual(gu.tag("2026.12.20.1"), "2026.12.20.1")
        self.assertEqual([gu.kind(c) for c in ("stable", "testing", "2026.1.1.1", "2026.12.20.1")],
                         ["stable", "testing", "fixed", "fixed"])


class Current(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.config_dir = os.path.join(self.dir, "config")
        os.makedirs(self.config_dir)
        self.paths = {name: os.path.join(self.dir, name) for name in ("settings", "status", "roles")}
        patches = [mock.patch.object(gu, "SERVER_SETTINGS", self.paths["settings"]),
                   mock.patch.object(gu, "SERVER_STATUS", self.paths["status"]),
                   mock.patch.object(gu, "SERVER_ROLES", self.paths["roles"])]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, name, data):
        with open(self.paths[name], "w", encoding="utf-8") as f:
            json.dump(data, f)

    def device(self, **keys):
        data = {"version": 1, "room": "r12", "number": "02", **keys}
        with open(os.path.join(self.config_dir, "device.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_device_alone(self):
        self.device()
        self.assertEqual(gu.current_from(config.load_applied("device", self.config_dir), "r12"),
                         {"channel": "stable", "source": "device"})
        self.device(updates="2026.12.20.1")
        self.assertEqual(gu.current_from(config.load_applied("device", self.config_dir), "r12")["channel"],
                         "2026.12.20.1")

    def test_paired_device_follows_the_server(self):
        self.device(updates="testing")
        self.write("status", {"kind": "server", "fingerprint": "ab" * 32, "name": "r12-01",
                              "updates": "2026.12.19.2"})
        found = gu.current_from(config.load_applied("device", self.config_dir), "r12")
        self.assertEqual(found["channel"], "2026.12.19.2")
        self.assertEqual(found["source"], "server")
        # Paired with a cache only: the device's own channel.
        self.write("status", {"kind": "cache", "fingerprint": "ab" * 32, "updates": "2026.12.19.2"})
        self.assertEqual(gu.current_from(config.load_applied("device", self.config_dir), "r12"),
                         {"channel": "testing", "source": "device"})

    def test_school_server_follows_its_own_policy(self):
        self.device(updates="testing")
        self.write("roles", {"server": True})
        self.write("settings", {"distribute": True, "updates": {"updates": "stable", "rooms": {"r12": "testing"}}})
        self.assertEqual(gu.current_from(config.load_applied("device", self.config_dir), "r12"),
                         {"channel": "testing", "source": "school"})
        self.assertEqual(gu.current_from(config.load_applied("device", self.config_dir), "r13"),
                         {"channel": "stable", "source": "school"})


class DeviceJson(unittest.TestCase):
    def problems(self, updates):
        doc = config.parse("device.json", json.dumps({"version": 1, "room": "r1", "number": "1",
                                                       "updates": updates}).encode())
        return config.check_document("device", doc)

    def test_values(self):
        for good in ("stable", "testing", "2026.12.20.1", "2026.12.20.12"):
            self.assertEqual(self.problems(good), [], good)
        for bad in ("Stable", "latest", "2026.12.20", "2026.12.20.0", "", 1):
            self.assertTrue(self.problems(bad), bad)


class Versions(unittest.TestCase):
    def test_tested_versions_newest_first(self):
        tested = ["2026.12.9.1", "2026.12.19.10", "2026.12.19.9", "2026.12.20.1", "2026.12.18.1"]
        tags = ["latest", "testing", "stable", "trial-x-12"] + tested + ["build-" + v for v in tested]
        # Untested: a version tag from before the build tag, a build that
        # failed its VM test (build tag only).
        tags += ["2026.12.21.1", "build-2026.12.21.2"]
        result = mock.Mock(returncode=0, stdout="\n".join(tags) + "\n", stderr="")
        with mock.patch("subprocess.run", return_value=result) as run:
            versions = gu.available_versions("ghcr.io/example/os", limit=3)
        self.assertEqual(versions, ["2026.12.20.1", "2026.12.19.10", "2026.12.19.9"])
        self.assertIn("--list-tags", run.call_args[0][0])

    def test_registry_error(self):
        result = mock.Mock(returncode=125, stdout="", stderr="no route")
        with mock.patch("subprocess.run", return_value=result):
            with self.assertRaises(OSError):
                gu.available_versions("ghcr.io/example/os")


class Repository(unittest.TestCase):
    def test_override_without_tag(self):
        with tempfile.TemporaryDirectory() as d:
            override = os.path.join(d, "update-image")
            for text, expected in (("10.0.2.2:5000/wi-wissen/goldfish-os:latest\n", "10.0.2.2:5000/wi-wissen/goldfish-os"),
                                   ("10.0.2.2:5000/wi-wissen/goldfish-os", "10.0.2.2:5000/wi-wissen/goldfish-os")):
                with open(override, "w", encoding="utf-8") as f:
                    f.write(text)
                with mock.patch.object(gu, "IMAGE_OVERRIDE", override):
                    self.assertEqual(gu.repository(), expected)
                    self.assertEqual(gu.reference("testing"), expected + ":testing")


if __name__ == "__main__":
    unittest.main()
