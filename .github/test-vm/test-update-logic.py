#!/usr/bin/env python3
"""goldfish-update without a device: the real script with a stand-in for
bootc, ostree and the other programs it calls. Checks that a device never
goes back to an older version on its own (docs/SPEC.md, On the device), and
that the admin's choice of another channel or an older version still works.
The VM tests do the rest (run-test.sh, checks 3 and 8)."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SYSTEM = os.path.join(HERE, "../../system")
sys.path.insert(0, os.path.join(SYSTEM, "usr/lib/goldfish"))
import goldfish_common  # noqa: E402

IMAGE = "ghcr.io/school/goldfish-os"
# What bootc would answer lies in state.json: the booted, staged and followed
# image, and the version the registry gives to the check and to the download.
BOOTC = r'''#!/usr/bin/python3
import json, os, sys
path = os.environ["FAKE_STATE"]
state = json.load(open(path))
args = sys.argv[1:]
with open(path + ".log", "a") as log:
    log.write(" ".join(args) + "\n")
if args[0] == "status":
    entry = lambda v: None if v is None else {"image": {"version": v}}
    print(json.dumps({"spec": {"image": {"image": state["follows"], "transport": state.get("transport", "registry")}},
                      "status": {"booted": entry(state["booted"]), "staged": entry(state["staged"])}}))
elif args[:2] == ["upgrade", "--check"]:
    offered = state["check"]
    if offered in (state["booted"], state["staged"]):
        print("No changes in: x")
    else:
        print("Update available for: x\n  Version: " + offered if offered else "Update available for: x")
elif args[0] in ("upgrade", "switch"):
    if args[0] == "switch":
        state["follows"] = args[-1]
    if state["download"] != state["booted"] or args[0] == "switch":
        state["staged"] = state["download"]
json.dump(state, open(path, "w"))
'''
OSTREE = r'''#!/usr/bin/python3
import json, os, sys
path = os.environ["FAKE_STATE"]
state = json.load(open(path))
assert sys.argv[1:] == ["admin", "undeploy", "0"] and state["staged"], sys.argv
state["staged"] = None
json.dump(state, open(path, "w"))
'''


class Update(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        for path in ("bin", "run", "var"):
            os.mkdir(f"{self.root}/{path}")
        self.program("bootc", BOOTC)
        self.program("ostree", OSTREE)
        self.program("systemd-inhibit", '#!/bin/bash\nwhile [[ "$1" == --* ]]; do shift; done\nexec "$@"\n')
        self.program("loginctl", "#!/bin/sh\n")
        self.program("systemctl", "#!/bin/sh\n")
        # The channel comes from a file here, the comparison from the real program.
        self.program("channel", f'#!/bin/bash\n[ $# = 0 ] || exec python3 {self.root}/real-channel "$@"\ncat "{self.root}/channel.json"\n')
        with open(f"{SYSTEM}/usr/libexec/goldfish/goldfish-update-channel", encoding="utf-8") as f:
            text = f.read().replace("/usr/lib/goldfish", f"{SYSTEM}/usr/lib/goldfish")
        with open(f"{self.root}/real-channel", "w", encoding="utf-8") as f:
            f.write(text)
        with open(f"{SYSTEM}/usr/libexec/goldfish/goldfish-update", encoding="utf-8") as f:
            text = f.read()
        for old, new in (("/usr/libexec/goldfish/goldfish-update-channel", f"{self.root}/bin/channel"),
                         ("/usr/libexec/goldfish/env-value", f"{self.root}/bin/env-value"),
                         ("/usr/share/goldfish/school.env", os.path.join(HERE, "../../config/school.env")),
                         ("/run/goldfish", f"{self.root}/run"), ("/var/lib/goldfish", f"{self.root}/var")):
            self.assertIn(old, text)
            text = text.replace(old, new)
        self.program("goldfish-update", text)
        with open(f"{SYSTEM}/usr/libexec/goldfish/env-value", encoding="utf-8") as f:
            self.program("env-value", f.read())
        self.channel("testing")
        self.bootc(booted="2026.12.20.2", staged=None, follows=f"{IMAGE}:testing", check="2026.12.20.2",
                   download="2026.12.20.2")

    def tearDown(self):
        self.tmp.cleanup()

    def program(self, name, text):
        with open(f"{self.root}/bin/{name}", "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(f"{self.root}/bin/{name}", 0o755)

    def channel(self, name):
        tag = {"stable": "latest"}.get(name, name)
        with open(f"{self.root}/channel.json", "w", encoding="utf-8") as f:
            json.dump({"channel": name, "source": "device", "image": f"{IMAGE}:{tag}"}, f)

    def bootc(self, **changes):
        path = f"{self.root}/state.json"
        state = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                state = json.load(f)
        state.update(changes)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state, f)
        return state

    def offer(self, version, download=None):
        self.bootc(check=version, download=download or version)

    def restart(self):
        state = self.bootc()
        if state["staged"]:
            self.bootc(booted=state["staged"], staged=None)

    def run_update(self, *args):
        """(succeeded, update-state.json, staged version)"""
        environment = dict(os.environ, PATH=f"{self.root}/bin:{os.environ['PATH']}", LANG="C",
                           FAKE_STATE=f"{self.root}/state.json")
        process = subprocess.run([f"{self.root}/bin/goldfish-update", *args], env=environment,
                                 capture_output=True, text=True, timeout=60)
        self.output = process.stdout + process.stderr
        self.assertTrue(os.path.exists(f"{self.root}/var/update-state.json"), self.output)
        with open(f"{self.root}/var/update-state.json", encoding="utf-8") as f:
            return process.returncode == 0, json.load(f), self.bootc()["staged"]

    def assert_refused(self, version, *args):
        done, state, staged = self.run_update(*args)
        self.assertFalse(done, self.output)
        self.assertIsNone(staged)
        self.assertEqual((state["result"], state["update_staged"], state["update_available"]), ("failed", False, False))
        self.assertIn(version, goldfish_common.update_error(state["error"]))

    def test_a_newer_version_is_installed(self):
        self.offer("2026.12.21.1")
        done, state, staged = self.run_update()
        self.assertTrue(done, self.output)
        self.assertEqual((staged, state["staged_version"], state["newest_version"]), ("2026.12.21.1",) * 3)

    def test_an_older_version_is_refused_before_the_download(self):
        self.offer("2026.12.20.1")
        self.assert_refused("2026.12.20.1")
        self.assert_refused("2026.12.20.1", "--check-only")
        with open(f"{self.root}/state.json.log", encoding="utf-8") as f:
            self.assertNotIn("upgrade --quiet", f.read())

    def test_another_answer_to_the_download_is_removed(self):
        self.offer("2026.12.21.1", download="2026.12.19.1")
        self.assert_refused("2026.12.19.1")

    def test_an_image_that_hides_its_version_is_refused(self):
        self.offer("", download="unknown")
        self.assert_refused("unknown")

    def test_the_previous_version_from_the_boot_menu_does_not_lower_the_mark(self):
        self.offer("2026.12.22.1")
        self.assertTrue(self.run_update()[0])
        self.restart()
        self.bootc(booted="2026.12.20.2")   # chosen in the boot menu
        self.offer("2026.12.21.1")
        self.assert_refused("2026.12.21.1")
        self.offer("2026.12.22.1")
        self.assertEqual(self.run_update()[::2], (True, "2026.12.22.1"))

    def test_the_admin_may_go_back(self):
        # To the channel Stabil, which is behind Test ...
        self.channel("stable")
        self.offer("2026.12.10.1")
        self.assertEqual(self.run_update()[::2], (True, "2026.12.10.1"))
        # ... also when it is asked again before the restart, and after it.
        self.assertEqual(self.run_update()[::2], (True, "2026.12.10.1"))
        self.restart()
        self.assertEqual(self.run_update()[::2], (True, None))
        self.offer("2026.12.9.1")
        self.assert_refused("2026.12.9.1")
        # ... and to an older fixed version, but only to that one.
        self.channel("2026.12.1.3")
        self.offer("2026.12.1.3")
        self.assertEqual(self.run_update()[::2], (True, "2026.12.1.3"))
        self.restart()
        self.channel("2026.12.1.2")
        self.offer("2026.12.1.1")
        self.assert_refused("2026.12.1.1")

    def test_an_image_from_the_stick_starts_at_its_own_version(self):
        self.bootc(transport="oci")
        self.offer("2026.12.19.1")
        self.assert_refused("2026.12.19.1")

    def test_the_versions_of_the_vm_test(self):
        self.offer("2026.12.20.2-next")
        self.assertEqual(self.run_update()[::2], (True, "2026.12.20.2-next"))
        self.restart()
        self.channel("testing")
        self.offer("2026.12.20.2")
        self.assert_refused("2026.12.20.2")


class Age(unittest.TestCase):
    def test_age(self):
        now = datetime(2027, 3, 1, 12, tzinfo=timezone.utc)
        self.assertEqual(goldfish_common.system_age_days("2026-12-31T08:00:00Z", now), 60)
        self.assertEqual(goldfish_common.system_age_days("2026-12-30T08:00:00Z", now), 61)
        for unknown in ("unknown", "", None, "2027-04-01T00:00:00Z"):
            self.assertIsNone(goldfish_common.system_age_days(unknown, now))


if __name__ == "__main__":
    unittest.main()
