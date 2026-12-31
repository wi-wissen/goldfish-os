#!/usr/bin/python3
"""Unit tests of the device side of the caches (server/goldfish-cache-client),
without a VM:

    python3 -m unittest server/tests/test_cache_client.py

Checks: a cache whose certificate for port 47111 is a CA or names another
host is not used; with a school server only its list counts, neither the
key proof nor a password; without one both do; the school server takes only
the announcement of a real cache and hands it out after the approval. The VM
test does the rest (.github/test-vm/server-cache-test.sh).
"""

import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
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
service = load("goldfish-server")
gc, gs = client.gc, client.gs


class Case(unittest.TestCase):
    """A device with its files in a directory of its own, and a network of
    peers: {address: {"pem", "answers": {(method, path): (code, data)}}}."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = directory.name
        self.peers, self.calls, self.logged = {}, [], []
        self.role, self.found, self.key = {"server": False, "cache": False}, [], "a2V5"
        for module, name, value in (
                (gs, "CLIENT_DIR", self.dir), (gs, "PAIRED_CERT", self.dir + "/server.crt"),
                (gs, "PAIRING", self.dir + "/pairing.json"), (gc, "CACHES", self.dir + "/caches.json"),
                (gc, "DEVICE_CACHE_STATUS", self.dir + "/cache-status.json"), (gc, "ANCHORS", self.dir + "/anchors"),
                (gc, "CERTS_D", self.dir + "/certs.d"), (gc, "REGISTRIES_CONF", self.dir + "/registries.conf"),
                (gs, "fetch_certificate", self.fetch), (gs, "call", self.call),
                (gs, "discover", lambda _s: self.found), (gs, "server_address", lambda e: e["name"] + ".local"),
                (gc, "CACHES_ON_SERVER", self.dir + "/caches-on-server.json"), (client, "roles", lambda: self.role),
                (client.config, "load_applied", lambda topic, *_: {"key": self.key} if topic == "server" else {}),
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
        answer = self.peers[address]["answers"].get((method, path), (404, {}))
        return answer(body) if callable(answer) else answer

    def cache(self, name, pem=None):
        """A cache NAME in the network; returns its entry as a device keeps it."""
        address, identity = name + ".local", certificate(f"DNS:{name}")
        self.peers[address] = {"pem": identity, "answers": {("GET", "/v1/cache"): (200, {
            "name": name, "room": name.split("-")[0],
            "certificate": pem or certificate(f"DNS:{name}.local,DNS:{name},IP:10.0.0.9", f"/CN={name}.local")}),
            # The school's key: every one of these caches holds it.
            ("POST", "/v1/key/start"): lambda body: (200, {"server_nonce": "n", "proof": gs.key_mac(
                self.key, "server", gs.pem_fingerprint(identity), body["device_nonce"], "n")})}}
        self.found.append({"name": name, "roles": ["cache"], "room": name.split("-")[0]})
        return {"name": name, "address": address, "room": name.split("-")[0],
                "fingerprint": gs.pem_fingerprint(identity)}

    def pair_with_server(self, listed):
        """The device is paired with the school server, which hands out LISTED."""
        pem = certificate("DNS:r12-01")
        self.peers["r12-01.local"] = {"pem": pem, "answers": {("GET", "/v1/caches"): (200, {"caches": listed})}}
        with open(gs.PAIRED_CERT, "w", encoding="ascii") as f:
            f.write(pem)
        gs.write_pairing({"kind": "server", "address": "r12-01.local", "fingerprint": gs.pem_fingerprint(pem),
                          "token": "t"})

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
        self.found.clear()
        for pem, used in ((certificate("DNS:r12-03.local", "/CN=r12-03.local"), True),
                          (certificate("DNS:r12-03.local", "/CN=r12-03.local", basicConstraints="CA:TRUE"), False)):
            client.save_caches({entry["fingerprint"]: dict(entry, by="password", certificate=pem)})
            client.refresh()
            self.assertEqual("certificate" in self.known()["r12-03"], used)
            self.assertEqual(os.path.exists(gc.REGISTRIES_CONF), used)


class WhichCachesTest(Case):
    def test_with_a_school_server_only_its_list(self):
        listed, other, typed = self.cache("r12-03"), self.cache("r21-01"), self.cache("r30-01")
        client.save_caches({typed["fingerprint"]: dict(typed, by="password"),
                            other["fingerprint"]: dict(other, by="key")})
        self.pair_with_server([listed])
        client.refresh()
        self.assertEqual({n: c["by"] for n, c in self.known().items()}, {"r12-03": "server"})
        self.assertFalse([c for c in self.calls if c[2] == "/v1/key/start"])  # nobody is asked for the key
        self.assertEqual(os.listdir(gc.CERTS_D), ["r12-03.local:47111"])

    def test_a_cache_removed_on_the_school_server_goes(self):
        """Also one this device had pinned itself by the school's key."""
        entry = self.cache("r12-03")
        client.refresh()
        self.assertEqual(self.known()["r12-03"]["by"], "key")
        for device in ("a", "b"):  # announced again under another id: not approved
            gc.announce(device, entry)
        gc.approve("a", entry["fingerprint"])
        for listed in (["r12-03"], []):
            self.pair_with_server(list(gc.approved_caches().values()))
            client.refresh()
            self.assertEqual(list(self.known()), listed)
            gc.withdraw("a")  # "Gerät entfernen"
        self.assertEqual(os.listdir(gc.CERTS_D), [])
        self.assertFalse([c for c in client.gc.read_json(gc.DEVICE_CACHE_STATUS)["caches"]])

    def test_the_school_server_is_away(self):
        listed = self.cache("r12-03")
        self.cache("r21-01")
        self.pair_with_server([listed])
        client.refresh()
        del self.peers["r12-01.local"]
        client.refresh()
        self.assertEqual(list(self.known()), ["r12-03"])  # the last list, and still not r21-01
        # It answers again, with an empty list.
        self.pair_with_server([])
        client.refresh()
        self.assertEqual(self.known(), {})
        self.assertFalse(os.path.exists(gc.REGISTRIES_CONF))

    def test_on_the_school_server_itself_its_own_list(self):
        approved, waiting = self.cache("r12-03"), self.cache("r21-01")
        self.role["server"] = True
        for device, entry in (("a", approved), ("b", waiting)):
            gc.announce(device, entry)
        gc.approve("a", approved["fingerprint"])
        client.refresh()
        self.assertEqual(list(self.known()), ["r12-03"])

    def test_without_a_school_server(self):
        self.cache("r21-01")
        typed, old = self.cache("r30-01"), self.cache("r12-03")
        del self.peers["r12-03.local"]
        self.found[:] = [e for e in self.found if e["name"] == "r21-01"]
        client.save_caches({typed["fingerprint"]: dict(typed, by="password"),
                            old["fingerprint"]: dict(old, by="server")})
        client.refresh()
        self.assertEqual({n: c["by"] for n, c in self.known().items()}, {"r21-01": "key", "r30-01": "password"})
        self.key = ""
        client.save_caches({})
        client.refresh()
        self.assertEqual(self.known(), {})

    def test_an_announcement_alone_replaces_no_cache(self):
        good = self.cache("r12-03")
        client.save_caches({good["fingerprint"]: dict(good, by="password")})
        client.refresh()
        self.assertTrue(self.known()["r12-03"].get("certificate"))
        # Someone announces the same name, without the school's key.
        real, self.found[:] = self.peers["r12-03.local"], []
        self.cache("r12-03")
        self.peers["r12-03.local"]["answers"][("POST", "/v1/key/start")] = (404, {})
        client.refresh()
        self.assertEqual(self.known()["r12-03"]["fingerprint"], good["fingerprint"])
        self.assertNotIn("certificate", self.known()["r12-03"])  # and nobody uses it
        self.assertFalse(os.path.exists(gc.REGISTRIES_CONF))
        # The cache itself is back.
        self.peers["r12-03.local"] = real
        client.refresh()
        self.assertTrue(self.known()["r12-03"].get("certificate"))

    def test_a_new_cache_with_the_key_replaces_the_old_one(self):
        old = self.cache("r12-03")
        client.save_caches({old["fingerprint"]: dict(old, by="key")})
        self.found.clear()
        new = self.cache("r12-03")  # installed again
        client.refresh()
        self.assertEqual([c["fingerprint"] for c in client.load_caches().values()], [new["fingerprint"]])
        self.assertTrue(self.known()["r12-03"].get("certificate"))

    def test_the_cache_hears_whether_it_is_approved(self):
        self.pair_with_server([])
        self.role["cache"] = True
        for approved, word in ((False, "waiting"), (True, "approved")):
            self.peers["r12-01.local"]["answers"][("POST", "/v1/caches/announce")] = (200, {"approved": approved})
            client.refresh()
            self.assertEqual(gc.read_json(gc.DEVICE_CACHE_STATUS)["approval"], word)


class ServiceTest(Case):
    """/v1/caches and /v1/caches/announce of the school server."""

    def setUp(self):
        super().setUp()
        for name, value in (("DEVICES", self.dir + "/devices.json"),):
            patch = mock.patch.object(gs, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(service, "log", self.logged.append)
        patch.start()
        self.addCleanup(patch.stop)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), service.Handler)
        self.server.roles, self.server.devices = ["server"], service.Devices()
        self.tokens = {name: self.server.devices.pair(name, name) for name in ("cache", "device")}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, name, path, body=None):
        request = urllib.request.Request(f"http://127.0.0.1:{self.server.server_address[1]}{path}",
                                         data=None if body is None else json.dumps(body).encode(),
                                         headers={"Authorization": "Bearer " + self.tokens[name]})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=10) as answer:
                return answer.status, json.load(answer)
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.load(error)

    def test_announced_approved_handed_out(self):
        entry = self.cache("r12-03")
        self.assertEqual(self.ask("cache", "/v1/caches/announce", entry), (200, {"ok": True, "approved": False}))
        self.assertEqual(self.ask("device", "/v1/caches"), (200, {"caches": []}))
        self.assertEqual(self.ask("cache", "/v1/android/sources")[0], 403)
        gc.approve("cache", entry["fingerprint"])
        self.assertEqual(self.ask("cache", "/v1/caches/announce", entry), (200, {"ok": True, "approved": True}))
        self.assertEqual(self.ask("device", "/v1/caches"), (200, {"caches": [entry]}))
        self.ask("cache", "/v1/caches/announce", {"fingerprint": ""})
        self.assertEqual(self.ask("device", "/v1/caches"), (200, {"caches": []}))

    def test_only_a_real_cache_is_listed(self):
        entry = self.cache("r12-03")
        self.assertEqual(self.ask("cache", "/v1/caches/announce", dict(entry, fingerprint="b" * 64))[0], 409)
        self.assertEqual(self.ask("cache", "/v1/caches/announce", dict(entry, address="r99-01.local"))[0], 409)
        self.peers["r12-03.local"]["answers"][("GET", "/v1/cache")] = (404, {})  # a device without the role
        self.assertEqual(self.ask("cache", "/v1/caches/announce", entry)[0], 409)
        bad = self.cache("r21-01", certificate("DNS:r21-01.local,DNS:ghcr.io", "/CN=r21-01.local"))
        self.assertEqual(self.ask("cache", "/v1/caches/announce", bad)[0], 409)
        self.assertEqual(gc.announced_caches(), {})


if __name__ == "__main__":
    unittest.main()
