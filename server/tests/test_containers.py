#!/usr/bin/python3
"""Unit tests of the containers' versions (server/newest-containers.py),
with a registry that is only a list of tags."""

import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

sys.dont_write_bytecode = True
SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
spec = importlib.util.spec_from_file_location("newest_containers", os.path.join(SERVER, "newest-containers.py"))
nc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nc)

loader = importlib.machinery.SourceFileLoader("old_containers", os.path.join(SERVER, "goldfish-old-containers"))
oc = importlib.util.module_from_spec(importlib.util.spec_from_loader("old_containers", loader))
loader.exec_module(oc)

DIGEST = "sha256:" + "ab" * 32


class NewestTest(unittest.TestCase):
    def test_only_the_series_counts(self):
        tags = ["1.30.9-alpine", "1.30.10-alpine", "1.30.11", "1.30.11-alpine-slim", "1.31.2-alpine", "1.30-alpine",
                "stable-alpine", "x1.30.99-alpine", "latest"]
        self.assertEqual(nc.newest(tags, "1.30.*-alpine"), "1.30.10-alpine")
        self.assertIsNone(nc.newest(tags, "1.32.*-alpine"))

    def test_samba_takes_every_new_release_but_no_nightly(self):
        tags = ["v0.9", "v0.10", "v0.2", "nightly", "v0.11-nightly", "v0.10-centos-amd64", "v1.0", "latest"]
        self.assertEqual(nc.newest(tags, "v0.*"), "v0.10")

    def test_the_list_of_the_project(self):
        entries = nc.series()
        self.assertEqual(sorted(entries), ["nginx", "samba", "zot"])
        self.assertEqual(entries["samba"][1], "v0.*")

    def registry(self, tags, digest=DIGEST, fail=0):
        calls = []

        def run(command, **_kwargs):
            calls.append(command)
            if len(calls) <= fail:
                return subprocess.CompletedProcess(command, 1, "", "registry: timeout")
            out = json.dumps({"Tags": tags}) if command[1] == "list-tags" else digest + "\n"
            return subprocess.CompletedProcess(command, 0, out, "")
        return mock.patch.multiple(nc, subprocess=mock.Mock(run=run), time=mock.Mock()), calls

    def test_the_lock_is_what_the_units_need(self):
        patch, calls = self.registry(["v2.1.9", "v2.1.24"])
        with patch:
            reference = nc.resolve("ghcr.io/project-zot/zot", "v2.1.*")
        self.assertEqual(reference, f"ghcr.io/project-zot/zot:v2.1.24@{DIGEST}")
        self.assertIn("docker://ghcr.io/project-zot/zot:v2.1.24", calls[-1])
        # The rule of server/install.sh.
        with open(os.path.join(SERVER, "install.sh"), encoding="utf-8") as f:
            rule = re.search(r'\[\[ "\$value" =~ (\S+) \]\]', f.read()).group(1)
        self.assertRegex(reference, rule)

    def test_problems_stop_the_build(self):
        for tags, digest, fail in ((["v3.0.0"], DIGEST, 0), (["v2.1.1"], "", 0), (["v2.1.1"], DIGEST, 3)):
            patch, _calls = self.registry(tags, digest, fail)
            with patch, self.assertRaises(SystemExit):
                nc.resolve("ghcr.io/project-zot/zot", "v2.1.*")
        patch, _calls = self.registry(["v2.1.1"], DIGEST, 1)
        with patch:
            self.assertTrue(nc.resolve("ghcr.io/project-zot/zot", "v2.1.*"))


class OldImagesTest(unittest.TestCase):
    def test_only_former_versions_go(self):
        old, new, single = ("sha256:" + c * 64 for c in "123")
        lock = f"# comment\nnginx=docker.io/library/nginx:1.30.9-alpine@{new}\nzot=ghcr.io/project-zot/zot:v2.1.24@{new}\n"
        images = [
            {"Id": "former", "RepoDigests": [f"docker.io/library/nginx@{old}"]},
            # Podman lists the index and the one architecture.
            {"Id": "used", "RepoDigests": [f"docker.io/library/nginx@{single}", f"docker.io/library/nginx@{new}"]},
            {"Id": "former-zot", "RepoDigests": [f"ghcr.io/project-zot/zot@{old}"]},
            {"Id": "someone-elses", "RepoDigests": [f"docker.io/library/busybox@{old}"]},
            {"Id": "local", "RepoDigests": None},
        ]
        self.assertEqual(oc.old_images(images, lock), ["former", "former-zot"])
        self.assertEqual(oc.split("localhost:5000/a/b:1@sha256:x"), ("localhost:5000/a/b", "sha256:x"))


if __name__ == "__main__":
    unittest.main()
