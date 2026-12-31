#!/usr/bin/python3
"""Unit tests of the device side of the caches (server/goldfish-cache-client),
without a VM:

    python3 -m unittest server/tests/test_cache_client.py

Checks: a cache whose certificate for port 47111 is a CA or names another
host is not used. The VM test does the rest
(.github/test-vm/server-cache-test.sh).
"""

import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(REPO, "server"), os.path.join(REPO, "system/usr/lib/goldfish"), HERE]
sys.dont_write_bytecode = True
from test_cache import certificate  # noqa: E402


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_") + "_program", os.path.join(REPO, "server", name))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


client = load("goldfish-cache-client")
gc, gs = client.gc, client.gs


class Case(unittest.TestCase):
    """A device with its files in a directory of its own, and a network of
    peers: {address: {"pem", "answers": {(method, path): (code, data)}}}."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = directory.name
        self.peers, self.calls, self.logged = {}, [], []
        for module, name, value in (
                (gs, "CLIENT_DIR", self.dir), (gs, "PAIRED_CERT", self.dir + "/server.crt"),
                (gs, "PAIRING", self.dir + "/pairing.json"), (gc, "CACHES", self.dir + "/caches.json"),
                (gc, "DEVICE_CACHE_STATUS", self.dir + "/cache-status.json"), (gc, "ANCHORS", self.dir + "/anchors"),
                (gc, "CERTS_D", self.dir + "/certs.d"), (gc, "REGISTRIES_CONF", self.dir + "/registries.conf"),
                (gs, "fetch_certificate", self.fetch), (gs, "call", self.call), (gs, "discover", lambda _s: []),
                (gc, "current_addresses", lambda _a: []), (client, "own_fingerprint", lambda: "0" * 64),
                (client, "log", self.logged.append)):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        real = gc.subprocess.run
        patch = mock.patch.object(gc.subprocess, "run", lambda command, **more: (
            mock.Mock(returncode=0) if command[0] == "update-ca-trust" else real(command, **more)))
        patch.start()
        self.addCleanup(patch.stop)

    def fetch(self, address, timeout=8):
        if address not in self.peers:
            raise gs.ServerError(f"{address} is away", f"{address} ist weg")
        return self.peers[address]["pem"]

    def call(self, address, fingerprint, _pem, method, path, body=None, token=None, timeout=15):
        self.calls.append((address, method, path, body))
        if gs.pem_fingerprint(self.fetch(address)) != fingerprint:
            raise gs.ServerError("another certificate", "ein anderes Zertifikat")
        return self.peers[address]["answers"].get((method, path), (404, {}))

    def cache(self, name, pem=None):
        """A cache NAME in the network; returns its entry as a device keeps it."""
        address, identity = name + ".local", certificate(f"DNS:{name}")
        self.peers[address] = {"pem": identity, "answers": {("GET", "/v1/cache"): (200, {
            "name": name, "room": name.split("-")[0],
            "certificate": pem or certificate(f"DNS:{name}.local,DNS:{name},IP:10.0.0.9", f"/CN={name}.local")})}}
        return {"name": name, "address": address, "room": name.split("-")[0],
                "fingerprint": gs.pem_fingerprint(identity)}

    def known(self):
        return {c["name"]: c for c in client.load_caches().values()}


class CertificateTest(Case):
    def test_only_a_certificate_of_its_own_is_used(self):
        good = self.cache("r12-03")
        entries = [good,
                   self.cache("r21-01", certificate("DNS:r21-01.local", "/CN=r21-01.local",
                                                    basicConstraints="critical,CA:TRUE")),
                   self.cache("r30-01", certificate("DNS:r30-01.local,DNS:dl.flathub.org", "/CN=r30-01.local"))]
        client.save_caches({e["fingerprint"]: dict(e, by="password", certificate="kept from before") for e in entries})
        client.refresh()
        self.assertEqual({n for n, c in self.known().items() if c.get("certificate")}, {"r12-03"})
        self.assertEqual(os.listdir(gc.CERTS_D), ["r12-03.local:47111"])
        self.assertEqual(os.listdir(gc.ANCHORS), [gc.anchor_name(good)])
        self.assertIn("is a CA", "\n".join(self.logged))
        self.assertIn("also valid for 'DNS:dl.flathub.org'", "\n".join(self.logged))

    def test_a_certificate_kept_from_before_is_checked_too(self):
        entry = self.cache("r12-03")
        self.peers.clear()  # switched off
        for pem, used in ((certificate("DNS:r12-03.local", "/CN=r12-03.local"), True),
                          (certificate("DNS:r12-03.local", "/CN=r12-03.local", basicConstraints="CA:TRUE"), False)):
            client.save_caches({entry["fingerprint"]: dict(entry, by="password", certificate=pem)})
            client.refresh()
            self.assertEqual("certificate" in self.known()["r12-03"], used)
            self.assertEqual(os.path.exists(gc.REGISTRIES_CONF), used)


if __name__ == "__main__":
    unittest.main()
