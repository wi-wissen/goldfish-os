#!/usr/bin/python3
"""Unit tests of the caches (server/goldfish_cache.py), without a VM:

    python3 -m unittest server/tests/test_cache.py

Checks: the certificate of port 47111 is no CA, is valid for the cache's
own names only (a TLS connection under another name fails, a certificate
it signed is refused) and is made again only when the names change; a
device takes a certificate only if it is exactly one, no CA and valid for
the cache's own names and addresses alone; the school server hands a cache
out only with the admin's approval; the
order of the caches (own room first); the files for bootc and the trust
anchors, and that they are removed again with the cache; the entries the
school server keeps; the nginx configuration it writes; which app sources
go through a cache. The VM test does
the rest (.github/test-vm/server-cache-test.sh).
"""

import importlib.machinery
import importlib.util
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(REPO, "server"), os.path.join(REPO, "system/usr/lib/goldfish")]
import goldfish_cache as gc  # noqa: E402

CHECK_SOURCE_URL = gc.check_source_url
CHECK_PUBLISHER = gc.check_publisher

FP_A, FP_B = "a" * 64, "b" * 64

# What gc.ensure_cache_certificate asks openssl for.
EXTENSIONS = {"basicConstraints": "critical,CA:FALSE", "keyUsage": "critical,digitalSignature",
              "extendedKeyUsage": "serverAuth"}


def certificate(names="DNS:r21-01.local,DNS:r21-01,IP:192.168.1.5", subject="/CN=r21-01.local", **changes):
    """A self-signed certificate like that of a cache, with CHANGES to its
    extensions (None: left out)."""
    extensions = {**EXTENSIONS, "subjectAltName": names, **changes}
    with tempfile.TemporaryDirectory() as directory:
        config = directory + "/openssl.cnf"
        with open(config, "w", encoding="ascii") as f:
            f.write("[req]\ndistinguished_name=dn\n[dn]\n")
        command = ["openssl", "req", "-new", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                   "-nodes", "-keyout", directory + "/key", "-config", config, "-days", "10", "-subj", subject]
        for key, value in extensions.items():
            if value is not None:
                command += ["-addext", f"{key}={value}"]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout


class CertificateTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        patches = [mock.patch.object(gc, "CACHE_TLS", self.dir),
                   mock.patch.object(gc, "CACHE_CERT", self.dir + "/cache.crt"),
                   mock.patch.object(gc, "CACHE_KEY", self.dir + "/cache.key"),
                   mock.patch.object(gc, "own_names", lambda: ["DNS:r21-01.local", "DNS:r21-01", "IP:127.0.0.1"])]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_no_ca_own_names_root_key(self):
        self.assertTrue(gc.ensure_cache_certificate())
        self.assertFalse(gc.ensure_cache_certificate())  # unchanged names: same certificate
        text = subprocess.run(["openssl", "x509", "-noout", "-text", "-in", gc.CACHE_CERT],
                              capture_output=True, text=True, check=True).stdout
        self.assertIn("CA:FALSE", text)
        self.assertIn("TLS Web Server Authentication", text)
        self.assertEqual(gc.certificate_names(gc.cache_certificate()),
                         ["DNS:r21-01", "DNS:r21-01.local", "IP:127.0.0.1"])
        self.assertEqual(os.stat(gc.CACHE_KEY).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.dir).st_mode & 0o777, 0o700)

    def test_other_threads_make_folders_as_usual_meanwhile(self):
        self.addCleanup(os.umask, os.umask(0o022))
        modes, run = [], subprocess.run

        def openssl(*args, **more):
            folder = tempfile.mkdtemp(dir=self.dir) + "/of-another-thread"
            os.mkdir(folder, 0o755)
            modes.append(os.stat(folder).st_mode & 0o777)
            return run(*args, **more)

        with mock.patch.object(gc.subprocess, "run", openssl):
            gc.ensure_cache_certificate()
        self.assertEqual(modes, [0o755, 0o755])
        self.assertEqual(os.stat(gc.CACHE_KEY).st_mode & 0o777, 0o600)

    def test_new_names_new_certificate_same_key(self):
        gc.ensure_cache_certificate()
        key = open(gc.CACHE_KEY).read()
        with mock.patch.object(gc, "own_names", lambda: ["DNS:r21-01.local", "DNS:r21-01", "IP:127.0.0.2"]):
            self.assertTrue(gc.ensure_cache_certificate())
        self.assertEqual(open(gc.CACHE_KEY).read(), key)
        self.assertIn("IP:127.0.0.2", gc.certificate_names(gc.cache_certificate()))

    def serve_once(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(gc.CACHE_CERT, gc.CACHE_KEY)
        listener = socket.create_server(("127.0.0.1", 0))
        port = listener.getsockname()[1]

        def accept():
            for _ in range(2):
                connection, _ = listener.accept()
                try:
                    with context.wrap_socket(connection, server_side=True) as tls:
                        tls.recv(1)
                except (OSError, ssl.SSLError):
                    pass
            listener.close()
        threading.Thread(target=accept, daemon=True).start()
        return port

    def test_valid_only_for_own_names(self):
        gc.ensure_cache_certificate()
        port = self.serve_once()
        context = gc.tls_context(gc.cache_certificate())
        with socket.create_connection(("127.0.0.1", port)) as raw:
            with context.wrap_socket(raw, server_hostname="r21-01.local"):
                pass
        with socket.create_connection(("127.0.0.1", port)) as raw:
            with self.assertRaises(ssl.SSLCertVerificationError):
                context.wrap_socket(raw, server_hostname="dl.flathub.org")

    def test_cannot_sign_others(self):
        gc.ensure_cache_certificate()
        leaf_key, leaf_csr, leaf = (os.path.join(self.dir, n) for n in ("leaf.key", "leaf.csr", "leaf.crt"))
        subprocess.run(["openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                        "-subj", "/CN=dl.flathub.org", "-keyout", leaf_key, "-out", leaf_csr],
                       check=True, capture_output=True)
        subprocess.run(["openssl", "x509", "-req", "-in", leaf_csr, "-CA", gc.CACHE_CERT, "-CAkey", gc.CACHE_KEY,
                        "-days", "1", "-out", leaf], check=True, capture_output=True)
        result = subprocess.run(["openssl", "verify", "-CAfile", gc.CACHE_CERT, leaf], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0, result.stdout)


class CheckedCertificateTest(unittest.TestCase):
    """Which certificates of a cache's port 47111 a device takes."""

    def refused(self, pem, reason, name="r21-01", addresses=()):
        with self.assertRaisesRegex(ValueError, reason):
            gc.checked_certificate(pem, name, addresses)

    def test_a_cache_s_own_certificate(self):
        pem = certificate()
        self.assertEqual(gc.checked_certificate(pem, "r21-01"), pem)
        self.assertEqual(gc.checked_certificate(pem, "R21-01"), pem)
        directory = tempfile.mkdtemp()
        with mock.patch.object(gc, "CACHE_TLS", directory), mock.patch.object(gc, "CACHE_CERT", directory + "/crt"), \
                mock.patch.object(gc, "CACHE_KEY", directory + "/key"), \
                mock.patch.object(gc.socket, "gethostname", lambda: "r12-03"):
            gc.ensure_cache_certificate()
            self.assertTrue(gc.checked_certificate(gc.cache_certificate(), "r12-03",
                                                   [n[3:] for n in gc.own_names() if n.startswith("IP:")]))

    def test_a_ca_is_refused(self):
        self.refused(certificate(basicConstraints="critical,CA:TRUE"), "is a CA")
        self.refused(certificate(basicConstraints="CA:TRUE,pathlen:0"), "is a CA")
        self.refused(certificate(basicConstraints=None), "is a CA or does not say")
        self.refused(certificate(keyUsage="digitalSignature,keyCertSign"), "key usage")

    def test_a_foreign_name_is_refused(self):
        self.refused(certificate("DNS:r21-01.local,DNS:dl.flathub.org"), "dl.flathub.org")
        self.refused(certificate("DNS:r21-01.local,DNS:*.local"), "\\*.local")
        self.refused(certificate("DNS:r12-01.local"), "r12-01")
        self.refused(certificate("DNS:r21-01.local,email:a@b.de"), "email")
        self.refused(certificate(subject="/CN=dl.flathub.org"), "subject")
        self.refused(certificate(subject="/CN=r21-01.local/CN=dl.flathub.org"), "subject")
        self.refused(certificate(names="IP:192.168.1.5"), "names no host")
        # A cache that calls itself like a website.
        self.refused(certificate("DNS:dl.flathub.org", "/CN=dl.flathub.org"), "no device name", "dl.flathub.org")

    def test_addresses(self):
        self.refused(certificate("DNS:r21-01.local,IP:151.101.1.91"), "151.101.1.91")
        self.refused(certificate("DNS:r21-01.local,IP:2a04:4e42::347"), "2A04:4E42|2a04:4e42")
        self.refused(certificate("DNS:r21-01.local,IP:127.0.0.1"), "127.0.0.1")
        # A school network with public addresses: the one the cache is reached at.
        pem = certificate("DNS:r21-01.local,IP:151.101.1.91,IP:fd00::5,IP:10.0.0.7")
        self.assertEqual(gc.checked_certificate(pem, "r21-01", ["151.101.1.91"]), pem)

    def test_only_for_tls_servers(self):
        self.refused(certificate(extendedKeyUsage="serverAuth,codeSigning"), "TLS servers")
        self.refused(certificate(extendedKeyUsage=None), "TLS servers")

    def test_exactly_one_certificate(self):
        pem = certificate()
        self.refused(pem + certificate(basicConstraints="CA:TRUE"), "exactly one")
        self.refused(pem + "[p11-kit-object-v1]\nclass: certificate\n", "exactly one")
        self.refused("", "exactly one")
        self.refused(None, "exactly one")
        self.refused("-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n", "not a readable")

    def test_own_names_without_public_ipv6(self):
        links = [{"ifname": "eth0", "addr_info": [{"local": "10.1.2.3"}, {"local": "2003:e5::1"},
                                                  {"local": "fd12::1"}]},
                 {"ifname": "podman0", "addr_info": [{"local": "10.88.0.1"}]}]
        with mock.patch.object(gc.subprocess, "run",
                               return_value=mock.Mock(stdout=json.dumps(links))):
            self.assertEqual([n for n in gc.own_names() if n.startswith("IP:")], ["IP:10.1.2.3", "IP:fd12::1"])


class DeviceSideTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pem = {name: certificate(f"DNS:{name}.local,DNS:{name}", f"/CN={name}.local")
                   for name in ("r21-01", "r12-03")}

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        for name, value in (("ANCHORS", "anchors"), ("CERTS_D", "certs.d"),
                            ("REGISTRIES_CONF", "registries.conf.d/50-goldfish-cache.conf")):
            patch = mock.patch.object(gc, name, os.path.join(self.dir, value))
            patch.start()
            self.addCleanup(patch.stop)
        # openssl runs, update-ca-trust does not.
        self.run_mock, real = mock.Mock(), subprocess.run
        run = mock.patch.object(gc.subprocess, "run", lambda command, **more: (
            real if command[0] == "openssl" else self.run_mock)(command, **more))
        run.start()
        self.addCleanup(run.stop)

    def caches(self):
        return [{"name": "r21-01", "address": "r21-01.local", "room": "r21", "fingerprint": FP_B,
                 "certificate": self.pem["r21-01"]},
                {"name": "r12-03", "address": "r12-03.local", "room": "r12", "fingerprint": FP_A,
                 "certificate": self.pem["r12-03"]},
                {"name": "r30-01", "address": "192.168.1.5", "room": "r30", "fingerprint": "c" * 64}]

    def test_order_own_room_first(self):
        self.assertEqual([c["name"] for c in gc.ordered(self.caches(), "R12")], ["r12-03", "r21-01", "r30-01"])
        self.assertEqual([c["name"] for c in gc.ordered(self.caches(), "")], ["r12-03", "r21-01", "r30-01"])
        self.assertEqual([c["name"] for c in gc.ordered(self.caches(), "r30")], ["r30-01", "r12-03", "r21-01"])

    def test_files_and_removal(self):
        order = gc.ordered(self.caches(), "r21")
        self.assertTrue(gc.apply_trust(order, "ghcr.io", "wi-wissen/goldfish-os", log=lambda _t: None))
        conf = open(gc.REGISTRIES_CONF).read()
        self.assertIn('prefix = "ghcr.io/wi-wissen/goldfish-os"', conf)
        self.assertLess(conf.index("r21-01.local:47111/wi-wissen/goldfish-os"),
                        conf.index("r12-03.local:47111/wi-wissen/goldfish-os"))
        self.assertNotIn("192.168.1.5", conf)  # no certificate yet: not used
        self.assertEqual(sorted(os.listdir(gc.ANCHORS)),
                         [f"goldfish-cache-{'a' * 16}.p11-kit", f"goldfish-cache-{'b' * 16}.p11-kit"])
        self.assertEqual(open(os.path.join(gc.CERTS_D, "r21-01.local:47111", "ca.crt")).read(),
                         self.pem["r21-01"])
        self.run_mock.assert_called_with(["update-ca-trust", "extract"], check=False)
        # Unchanged: the trust store is not extracted again.
        self.run_mock.reset_mock()
        self.assertFalse(gc.apply_trust(order, "ghcr.io", "wi-wissen/goldfish-os", log=lambda _t: None))
        self.run_mock.assert_not_called()
        # r12-03 is dropped: its anchor and its certs.d directory go.
        os.makedirs(os.path.join(gc.CERTS_D, "other.example:5000"))
        self.assertTrue(gc.apply_trust(order[:1], "ghcr.io", "wi-wissen/goldfish-os", log=lambda _t: None))
        self.assertEqual(os.listdir(gc.ANCHORS), [f"goldfish-cache-{'b' * 16}.p11-kit"])
        self.assertTrue(open(os.path.join(gc.ANCHORS, f"goldfish-cache-{'b' * 16}.p11-kit")).read().startswith(
            "[p11-kit-object-v1]\nclass: certificate\ncertificate-category: authority\ntrusted: true\n" + self.pem["r21-01"]))
        self.assertEqual(sorted(os.listdir(gc.CERTS_D)), ["other.example:5000", "r21-01.local:47111"])
        # None left: no mirrors.
        gc.apply_trust([], "ghcr.io", "wi-wissen/goldfish-os", log=lambda _t: None)
        self.assertFalse(os.path.exists(gc.REGISTRIES_CONF))
        self.assertEqual(os.listdir(gc.ANCHORS), [])

    def test_a_refused_certificate_is_taken_out(self):
        order = gc.ordered(self.caches(), "r21")
        gc.apply_trust(order, "ghcr.io", "wi-wissen/goldfish-os", log=lambda _t: None)
        order[0]["certificate"] = certificate("DNS:r21-01.local", basicConstraints="CA:TRUE")
        logged = []
        self.assertTrue(gc.apply_trust(order, "ghcr.io", "wi-wissen/goldfish-os", log=logged.append))
        self.assertIn("r21-01 not used", logged[0])
        self.assertNotIn("certificate", order[0])
        self.assertEqual(os.listdir(gc.ANCHORS), [f"goldfish-cache-{'a' * 16}.p11-kit"])
        self.assertEqual(os.listdir(gc.CERTS_D), ["r12-03.local:47111"])
        self.assertNotIn("r21-01", open(gc.REGISTRIES_CONF).read())

    def test_clean_entry(self):
        self.assertEqual(gc.clean_entry({"name": "r21-01", "address": "r21-01.local", "fingerprint": FP_A.upper(),
                                         "room": "R21"})["room"], "r21")
        self.assertIsNone(gc.clean_entry({"name": "x", "address": "x", "fingerprint": "12", "room": ""}))
        self.assertIsNone(gc.clean_entry({"name": "x", "address": "", "fingerprint": FP_A, "room": ""}))
        self.assertIsNone(gc.clean_entry({"name": 1, "address": "x", "fingerprint": FP_A, "room": ""}))


class ApprovalTest(unittest.TestCase):
    """The school server's list: a cache is handed out only once approved."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        patch = mock.patch.object(gc, "CACHES_ON_SERVER", self.dir + "/state/caches.json")
        patch.start()
        self.addCleanup(patch.stop)
        self.entry = {"name": "r21-01", "address": "r21-01.local", "fingerprint": FP_A, "room": "r21"}

    def test_waits_for_the_approval(self):
        self.assertFalse(gc.announce("dev1", dict(self.entry, approved=True)))  # not for the device to say
        self.assertEqual(gc.approved_caches(), {})
        self.assertIsNone(gc.approve("dev1", FP_B))   # another certificate than the admin saw
        self.assertIsNone(gc.approve("dev2", FP_A))
        self.assertEqual(gc.approved_caches(), {})
        self.assertTrue(gc.approve("dev1", FP_A)["approved"])
        self.assertEqual(list(gc.approved_caches()), ["dev1"])
        self.assertTrue(gc.announce("dev1", self.entry))
        self.assertTrue(gc.announce("dev1", dict(self.entry, room="r22")))
        self.assertEqual(gc.approved_caches()["dev1"]["room"], "r22")
        self.assertFalse(gc.approve("dev1", FP_A, approved=False)["approved"])
        self.assertEqual(gc.approved_caches(), {})

    def test_an_approval_is_for_one_cache(self):
        for change in ({"fingerprint": FP_B}, {"address": "r12-01.local"}, {"name": "r12-01"}):
            gc.announce("dev1", self.entry)
            gc.approve("dev1", FP_A)
            self.assertFalse(gc.announce("dev1", dict(self.entry, **change)), change)
            self.assertEqual(gc.approved_caches(), {})
        gc.announce("dev1", self.entry)
        gc.approve("dev1", FP_A)
        self.assertFalse(gc.announce("dev2", self.entry))  # another device with the same words
        gc.withdraw("dev1")
        self.assertEqual(list(gc.announced_caches()), ["dev2"])
        self.assertFalse(gc.announce("dev1", self.entry))

    def test_two_writers(self):
        for number in range(20):
            gc.announce(f"dev{number}", self.entry)
        threads = [threading.Thread(target=gc.approve, args=(f"dev{n}", FP_A)) for n in range(20)] \
            + [threading.Thread(target=gc.announce, args=(f"new{n}", self.entry)) for n in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual((len(gc.approved_caches()), len(gc.announced_caches())), (20, 40))


class ConfigurationTest(unittest.TestCase):
    def test_nginx_and_zot(self):
        state = tempfile.mkdtemp()
        with mock.patch.object(gc, "CACHE_STATE", state + "/cache"), \
                mock.patch.object(gc, "CACHE_DATA", state + "/data"), \
                mock.patch.object(gc, "APPS_DATA", state + "/data/apps"), \
                mock.patch.object(gc, "IMAGE_DATA", state + "/data/image"), \
                mock.patch.object(gc, "EXTRA_DATA", state + "/data/extra-data"), \
                mock.patch.object(gc, "ANDROID_DATA", state + "/data/android"), \
                mock.patch.object(gc.os, "chown"):
            self.assertTrue(gc.write_configs(os.path.join(REPO, "server", "cache")))
            self.assertFalse(gc.write_configs(os.path.join(REPO, "server", "cache")))
            nginx = open(state + "/cache/nginx.conf").read()
        self.assertNotRegex(nginx, r"@[A-Z_]+@")
        self.assertIn("listen 47111 ssl;", nginx)
        self.assertIn("proxy_pass $origin$path$is_args$args;", nginx)
        self.assertIn('flathub "https://dl.flathub.org/repo/";', nginx)
        self.assertIn('flatpark "https://dl.flatpark.org/";', nginx)
        self.assertIn("proxy_ssl_verify on;", nginx)
        self.assertIn("proxy_cache off;", nginx)



OWN = "https://apps.example.org/repo/"


class AppSourcesTest(unittest.TestCase):
    """Which app sources go through a cache (goldfish-cache-client apps)."""
    CACHE = {"name": "r21-01", "address": "r21-01.local", "room": "r21", "certificate": "pem"}

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        loader = importlib.machinery.SourceFileLoader("cache_client", os.path.join(REPO, "server/goldfish-cache-client"))
        spec = importlib.util.spec_from_loader("cache_client", loader)
        self.client = importlib.util.module_from_spec(spec)
        loader.exec_module(self.client)
        self.urls = {"flathub": "https://dl.flathub.org/repo/"}
        self.unsigned, self.cache_has = set(), {OWN}
        for target, name, value in (
                (gc, "APP_SOURCES", self.dir + "/app-sources.json"), (gc, "CACHE_STATE", self.dir),
                (gc, "answers", lambda cache: True), (self.client, "load_caches", lambda: {FP_A: self.CACHE}),
                (self.client, "remote_urls", lambda: dict(self.urls)),
                (self.client, "unsigned_remotes", lambda: self.unsigned),
                (self.client, "offers", lambda cache, origin: origin in self.cache_has),
                (self.client, "status", lambda *args, **kwargs: None),
                (self.client, "roles", lambda: {"cache": False, "server": False}),
                (self.client, "log", lambda text: None), (self.client.subprocess, "run", self.flatpak)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def flatpak(self, command, **_options):
        if command[1] == "remote-add":
            self.urls[command[-2]] = command[-1]
        elif command[1] == "remote-modify":
            self.urls[command[-1]] = command[-2].partition("=")[2]
        return subprocess.CompletedProcess(command, 0, "", "")

    def ref(self, url=OWN, name="own", key="a2V5", more=""):
        path = f"{self.dir}/{len(os.listdir(self.dir))}.flatpakref"
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"[Flatpak Ref]\nName=org.example.App\nUrl={url}\nSuggestRemoteName={name}\n"
                    + (f"GPGKey={key}\n" if key else "") + more)
        return path

    def test_an_own_source_goes_through_the_cache_and_back(self):
        ref, there = self.ref(), f"https://r21-01.local:47111/{gc.source_path(OWN)}/"
        self.client.apps([ref])
        self.assertEqual(self.urls, {"flathub": "https://r21-01.local:47111/flathub/", "own": there})
        self.assertEqual(gc.app_sources(), ([OWN], {"flathub": "https://dl.flathub.org/repo/", "own": OWN}))
        with mock.patch.object(gc, "answers", lambda cache: False):
            self.client.apps([ref])
        self.assertEqual(self.urls, {"flathub": "https://dl.flathub.org/repo/", "own": OWN})
        self.client.apps([ref])
        self.assertEqual(self.urls["own"], there)
        self.cache_has = set()
        self.client.apps([ref])
        self.assertEqual(self.urls["own"], OWN)

    def test_a_source_that_left_the_list(self):
        self.client.apps([self.ref()])
        self.client.apps([])
        self.assertEqual(self.urls["own"], OWN)
        self.assertEqual(gc.app_sources(), ([], {"flathub": "https://dl.flathub.org/repo/", "own": OWN}))

    def test_what_stays_direct(self):
        """Unsigned sources, one the cache lacks, one whose runtime has a source of its own."""
        self.urls["loose"], self.unsigned = "https://loose.example/", {"loose"}
        before = dict(self.urls, flathub="https://r21-01.local:47111/flathub/")
        self.cache_has = {"https://loose.example/", "https://two.example/"}
        self.client.apps([self.ref(key=""), self.ref("http://plain.example/repo"), self.ref("https://loose.example"),
                          self.ref("https://new.example/"),
                          self.ref("https://two.example/", more="RuntimeRepo=https://two.example/r.flatpakrepo\n")])
        self.assertEqual(self.urls, before)

    def test_a_name_that_is_taken(self):
        self.client.apps([self.ref(name="flathub")])
        self.assertEqual(self.urls["flathub"], "https://r21-01.local:47111/flathub/")
        self.assertEqual(self.urls[gc.source_path(OWN)], f"https://r21-01.local:47111/{gc.source_path(OWN)}/")

    def test_the_installer_finds_the_remote(self):
        """goldfish-apps: the remote of a .flatpakref, also while it points to a cache."""
        loader = importlib.machinery.SourceFileLoader(
            "goldfish_apps", os.path.join(REPO, "system/usr/libexec/goldfish/goldfish-apps"))
        apps = importlib.util.module_from_spec(importlib.util.spec_from_loader("goldfish_apps", loader))
        loader.exec_module(apps)
        ref = self.ref(name="flathub")
        with mock.patch.object(apps, "APP_SOURCES", gc.APP_SOURCES), \
                mock.patch.object(apps, "flatpakref_path", lambda entry, download=True: ref), \
                mock.patch.object(apps, "remote_exists", lambda name: name in self.urls), \
                mock.patch.object(apps, "remote_of_url", lambda url: ""):
            self.client.apps([])
            self.assertEqual(apps.remote_ref("https://x/a.flatpakref", "org.example.App"), "")
            self.client.apps([ref])
            self.assertEqual(apps.remote_ref("https://x/a.flatpakref", "org.example.App"),
                             gc.source_path(OWN) + ":org.example.App")

    def test_addresses_for_nginx(self):
        self.assertEqual(gc.clean_origin("https://apps.example.org/repo"), OWN)
        for url in ("http://a.example/", "https://a.example/;}", "https://a.example/$x", 'https://a.example/"',
                    "https://user@a.example/", "https://a.example/?q", "https://a.example/\nx", "file:///x", "", None):
            self.assertEqual(gc.clean_origin(url), "", url)
        with open(gc.APP_SOURCES, "w", encoding="utf-8") as f:
            json.dump({"sources": [OWN, "https://a.example/;}/", 5]}, f)
        with mock.patch.multiple(gc, CACHE_DATA=self.dir, APPS_DATA=self.dir + "/apps", IMAGE_DATA=self.dir + "/image",
                                 EXTRA_DATA=self.dir + "/extra", ANDROID_DATA=self.dir + "/android"), \
                mock.patch.object(gc.os, "chown"):
            gc.write_configs(os.path.join(REPO, "server/cache"))
        with open(self.dir + "/nginx.conf", encoding="utf-8") as f:
            nginx = f.read()
        self.assertIn(f'{gc.source_path(OWN)} "{OWN}";', nginx)
        self.assertNotIn("a.example", nginx)


class ExtraDataTest(unittest.TestCase):
    """The fetcher behind nginx's /extra-data/, against a local HTTP server
    (the check of the source URL is replaced for it)."""

    def setUp(self):
        import hashlib
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        self.dir = tempfile.mkdtemp()
        self.data = os.urandom(5000)
        self.sha = hashlib.sha256(self.data).hexdigest()
        data = self.data
        test, self.asked, self.go = self, [], threading.Event()
        self.go.set()

        class Origin(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                test.asked.append(self.path)
                test.go.wait(10)
                if self.path == "/moved":
                    self.send_response(302)
                    self.send_header("Location", test.url)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.origin = ThreadingHTTPServer(("127.0.0.1", 0), Origin)
        threading.Thread(target=self.origin.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.origin.server_address[1]}/files/app.deb"
        patches = [mock.patch.object(gc, "CACHE_DATA", self.dir),
                   mock.patch.object(gc, "APPS_DATA", self.dir + "/apps"),
                   mock.patch.object(gc, "EXTRA_DATA", self.dir + "/extra-data"),
                   mock.patch.object(gc, "ANDROID_DATA", self.dir + "/android"),
                   mock.patch.object(gc, "FETCH_PORT", 0),
                   mock.patch.object(gc, "check_source_url", lambda url: None),
                   mock.patch.object(gc, "check_publisher", lambda url: None)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.fetcher = gc.start_extra_data_fetcher(log=lambda text: None)
        self.addCleanup(self.fetcher.server_close)
        self.addCleanup(self.fetcher.shutdown)
        self.addCleanup(self.origin.server_close)
        self.addCleanup(self.origin.shutdown)

    def get(self, sha, name, url=None, size=None):
        import http.client
        import urllib.parse
        query = "?" + urllib.parse.urlencode({"uri": url, "size": size}) if url else ""
        connection = http.client.HTTPConnection("127.0.0.1", self.fetcher.server_address[1], timeout=10)
        connection.request("GET", f"/extra-data/{sha}/{name}{query}")
        response = connection.getresponse()
        response.read()
        connection.close()
        return response.status, response.getheader("X-Accel-Redirect")

    def test_fetch_once_then_from_the_store(self):
        self.assertEqual(self.get(self.sha, "app.deb", self.url, len(self.data)),
                         (200, f"/extra-data-files/{self.sha}/app.deb"))
        with open(f"{self.dir}/extra-data/{self.sha}/app.deb", "rb") as f:
            self.assertEqual(f.read(), self.data)
        self.origin.shutdown()
        self.assertEqual(self.get(self.sha, "app.deb")[0], 200)

    def test_wrong_checksum_or_size_not_kept(self):
        self.assertEqual(self.get("0" * 64, "app.deb", self.url, len(self.data))[0], 502)
        self.assertEqual(self.get(self.sha, "app.deb", self.url, len(self.data) - 1)[0], 502)
        self.assertEqual(self.get(self.sha, "app.deb", self.url, len(self.data) + 1)[0], 502)
        self.assertEqual(os.listdir(self.dir + "/extra-data"), [])

    def test_refused_requests(self):
        self.assertEqual(self.get(self.sha, "app.deb")[0], 404)  # not stored, no uri
        self.assertEqual(self.get("ABC", "app.deb", self.url, 1)[0], 404)
        self.assertEqual(self.get(self.sha, "..", self.url, len(self.data))[0], 404)
        self.assertEqual(self.get(self.sha, "app.deb", self.url, gc.EXTRA_DATA_MAX + 1)[0], 404)

    def test_source_urls(self):
        for url in ("http://example.org/a", "https://127.0.0.1/a", "https://192.168.1.5/a", "file:///etc/passwd"):
            with self.assertRaises(ValueError):
                CHECK_SOURCE_URL(url)

    def test_only_the_publishers_of_the_apps(self):
        """The addresses the build found for the apps' own files."""
        hosts = self.dir + "/required-hosts.json"
        with open(hosts, "w", encoding="utf-8") as f:
            json.dump({"sources": [
                {"name": "Flathub", "role": "apps", "hosts": [{"host": "dl.flathub.org"}]},
                {"name": "dl.flatpark.org", "role": "apps", "extra_data": ["https://github.com/school/office/"],
                 "hosts": [{"host": "github.com"}, {"host": "release-assets.githubusercontent.com"}]}]}, f)
        load = gc.goldfish_hosts.load_sources
        with mock.patch.object(gc, "INSTALLED_APPS", self.dir + "/none"):
            with mock.patch.object(gc.goldfish_hosts, "load_sources", lambda: load(hosts)):
                self.assertEqual(CHECK_PUBLISHER("https://github.com/school/office/releases/download/v2/office.tar.gz"),
                                 {"github.com", "release-assets.githubusercontent.com"})
                for url in ("https://github.com/school/office2/a.deb",
                            "https://github.com/school/office/../../other/a.deb",
                            "https://github.com/school/office/%2e%2e/%2e%2e/other/a.deb",
                            "https://github.com.example.org/school/office/a.deb",
                            "https://release-assets.githubusercontent.com/x"):
                    with self.assertRaises(ValueError, msg=url):
                        CHECK_PUBLISHER(url)
            with mock.patch.object(gc.goldfish_hosts, "load_sources", lambda: None), self.assertRaises(ValueError):
                CHECK_PUBLISHER("https://github.com/school/office/a.deb")
            with mock.patch.object(gc, "check_publisher", CHECK_PUBLISHER):
                self.assertEqual(self.get(self.sha, "app.deb", self.url, len(self.data))[0], 502)
        self.assertEqual(self.asked, [])

    def test_a_redirect_leaves_only_to_known_hosts(self):
        origin = urllib.parse.urlsplit(self.url)
        moved = f"{origin.scheme}://{origin.netloc}/moved"
        for allowed, status in (({"release-assets.example"}, 502), ({origin.netloc}, 200), (None, 200)):
            with mock.patch.object(gc, "check_publisher", lambda url, hosts=allowed: hosts):
                self.assertEqual(self.get(self.sha, "app.deb", moved, len(self.data))[0], status, allowed)
            shutil.rmtree(gc.EXTRA_DATA, ignore_errors=True)

    def test_apps_the_school_added(self):
        """An app on the cache itself, installed or being installed."""
        app = self.dir + "/flatpak/app/org.example.Own/x86_64/stable/active"
        os.makedirs(app)
        with open(app + "/metadata", "w", encoding="utf-8") as f:
            f.write("[Application]\nname=org.example.Own\n\n[Extra Data]\nname=a.deb\nchecksum=00\nsize=5\n"
                    "uri=https://github.com/own/app/releases/download/v1/a.deb\n"
                    "uri-1=http://plain.example/x/y/z.deb\nname-1=z.deb\n")
        noted = self.dir + "/publishers.json"
        with mock.patch.object(gc, "INSTALLED_APPS", self.dir + "/flatpak"), \
                mock.patch.object(gc, "SCHOOL_PUBLISHERS", noted), \
                mock.patch.object(gc.goldfish_hosts, "load_sources", lambda: []):
            self.assertEqual(gc.school_publishers(), {"https://github.com/own/app/"})
            self.assertIsNone(CHECK_PUBLISHER("https://github.com/own/app/releases/download/v2/a.deb"))
            for url in ("https://github.com/own/other/a.deb", "https://github.com/own/app/../other/a.deb",
                        "http://plain.example/x/y/z.deb", "https://new.example/pool/a/b.deb"):
                with self.assertRaises(ValueError, msg=url):
                    CHECK_PUBLISHER(url)
            with open(noted, "w", encoding="utf-8") as f:
                json.dump(["https://new.example/pool/a/"], f)
            self.assertIsNone(CHECK_PUBLISHER("https://new.example/pool/a/b.deb"))

    def test_space_is_reserved_for_all_downloads_together(self):
        """Many requests at the same time cannot get more than the limit."""
        self.go.clear()
        with mock.patch.object(gc, "max_size_gib", lambda: 3.5 * len(self.data) / 2 ** 30):
            threads = [threading.Thread(target=self.get, args=(f"{i:064x}", "a", self.url, len(self.data)))
                       for i in range(12)]
            for thread in threads:
                thread.start()
            for _ in range(100):
                if len(self.asked) >= 3 and sum(t.is_alive() for t in threads) == 3:
                    break
                time.sleep(0.05)
            self.assertEqual((len(self.asked), sum(t.is_alive() for t in threads)), (3, 3))
            self.go.set()
            for thread in threads:
                thread.join()
        self.assertEqual(gc.RESERVED, {})

    def test_old_files_go_only_for_a_checked_one(self):
        old = f"{self.dir}/extra-data/{'1' * 64}/old.deb"
        os.makedirs(os.path.dirname(old))
        with open(old, "wb") as f:
            f.write(bytes(8192))
        os.utime(old, (1, 1))
        with mock.patch.object(gc, "max_size_gib", lambda: 12000 / 2 ** 30):
            self.assertEqual(self.get("0" * 64, "app.deb", self.url, len(self.data))[0], 502)
            self.assertEqual(self.get(self.sha, "app.deb", self.url, 11000)[0], 502)
            self.assertTrue(os.path.exists(old))
            self.assertEqual(self.get(self.sha, "app.deb", self.url, len(self.data))[0], 200)
        self.assertFalse(os.path.exists(os.path.dirname(old)))
        self.assertEqual(os.listdir(self.dir + "/extra-data"), [self.sha])

    def test_what_a_stop_cut_off_goes(self):
        rest = f"{self.dir}/extra-data/{self.sha}/.fetch-1-2"
        os.makedirs(os.path.dirname(rest))
        with open(rest, "wb") as f:
            f.write(b"x")
        gc.start_extra_data_fetcher(log=lambda text: None).server_close()
        self.assertFalse(os.path.exists(rest))


if __name__ == "__main__":
    unittest.main()
