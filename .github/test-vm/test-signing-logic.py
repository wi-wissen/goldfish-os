#!/usr/bin/env python3
"""Checks of the image signature's keys and rules without a registry
(build/image-signing.py, and the text Device Info shows); test-signing.sh
tests signing and refusing with real signatures."""

import base64
import importlib.util
import json
import os
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../..")
sys.path.insert(0, os.path.join(ROOT, "system/usr/lib/goldfish"))
import goldfish_common  # noqa: E402

spec = importlib.util.spec_from_file_location("image_signing", os.path.join(ROOT, "build/image-signing.py"))
signing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(signing)


def pem(number, kind="PUBLIC"):
    data = base64.b64encode(signing.P256 + bytes([number]) * 64).decode()
    return f"-----BEGIN {kind} KEY-----\n{data[:64]}\n{data[64:]}\n-----END {kind} KEY-----\n"


class KeysTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = self.tmp.name + "/config"
        os.makedirs(self.config + "/signing")
        os.makedirs(self.tmp.name + "/server")
        self.write("config/school.env", "# comment\nIMAGE=ghcr.io/Some-School/goldfish-os\n")
        self.write("server/containers.lock", "# comment\nzot=ghcr.io/project-zot/zot:v2@sha256:" + "0" * 64
                   + "\nnginx=docker.io/library/nginx:1-alpine\n")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text):
        with open(f"{self.tmp.name}/{path}", "w", encoding="utf-8") as f:
            f.write(text)

    def refused(self, *words):
        with self.assertRaises(signing.Problem) as caught:
            signing.install(self.config, self.tmp.name + "/root")
        for word in words:
            self.assertIn(word, str(caught.exception))
        self.assertFalse(os.path.exists(self.tmp.name + "/root"))

    def test_missing_and_unusable_keys_stop_the_build(self):
        self.refused("main.pub", "spare.pub", "config/signing/README.md")
        self.write("config/signing/main.pub", pem(1))
        self.refused("no spare.pub")
        self.write("config/signing/spare.pub", pem(1))
        self.refused("same key")
        self.write("config/signing/spare.pub", "ssh-ed25519 AAAA\n")
        self.refused("not a public key")
        self.write("config/signing/spare.pub", pem(2, "PRIVATE"))
        self.refused("private key")
        self.write("config/signing/spare.pub", pem(2))
        self.write("config/signing/main.private", "x")
        self.refused("main.private")

    def test_rules(self):
        for name, number in (("main", 1), ("spare", 2), ("next", 3)):
            self.write(f"config/signing/{name}.pub", pem(number))
        signing.install(self.config, self.tmp.name + "/root")
        with open(self.tmp.name + "/root" + signing.POLICY, encoding="utf-8") as f:
            policy = json.load(f)
        self.assertEqual(policy["default"], [{"type": "reject"}])
        docker = policy["transports"]["docker"]
        self.assertEqual(set(docker), {"ghcr.io/some-school/goldfish-os", "ghcr.io/project-zot/zot",
                                       "docker.io/library/nginx"})
        rule, = docker["ghcr.io/some-school/goldfish-os"]
        self.assertEqual(rule["type"], "sigstoreSigned")
        self.assertEqual(rule["keyPaths"], [f"/usr/share/goldfish/signing/{n}.pub" for n in ("main", "spare", "next")])
        self.assertEqual(rule["signedIdentity"], {"type": "matchRepository"})
        for path in rule["keyPaths"]:
            self.assertTrue(os.path.isfile(self.tmp.name + "/root" + path))
        # The installer's live system starts no containers of the school server.
        signing.install(self.config, self.tmp.name + "/live", installer=True)
        with open(self.tmp.name + "/live" + signing.POLICY, encoding="utf-8") as f:
            self.assertEqual(set(json.load(f)["transports"]["docker"]), {"ghcr.io/some-school/goldfish-os"})

    def test_the_repository_itself(self):
        """Every container of the school server is known to the rules."""
        pinned = signing.pinned_repositories(os.path.join(ROOT, "server/containers.lock"))
        self.assertEqual(pinned, ["ghcr.io/project-zot/zot", "docker.io/library/nginx",
                                  "quay.io/samba.org/samba-server"])


class DeviceInfoTest(unittest.TestCase):
    def test_a_refused_image_is_explained(self):
        for text in ("error: failed to invoke method OpenImage: A signature was required, but no signature exists",
                     "cryptographic signature verification failed: invalid signature when validating",
                     'Signature for identity "x" is not accepted', "Running image docker://x is rejected by policy."):
            self.assertIn("ignatur", goldfish_common.update_error(text))
            self.assertNotIn(text, goldfish_common.update_error(text))
        for text in ("", "dial tcp: lookup ghcr.io: no such host"):
            self.assertEqual(goldfish_common.update_error(text), text)


if __name__ == "__main__":
    unittest.main()
