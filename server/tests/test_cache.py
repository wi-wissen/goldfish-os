#!/usr/bin/python3
"""Unit tests of the caches (server/goldfish_cache.py), without a VM:

    python3 -m unittest server/tests/test_cache.py

Checks: the certificate of port 47111 is no CA, is valid for the cache's
own names only (a TLS connection under another name fails, a certificate
it signed is refused) and is made again only when the names change; the
order of the caches (own room first); the files for bootc and the trust
anchors, and that they are removed again with the cache; the entries the
school server keeps; the nginx configuration it writes. The VM test does
the rest (.github/test-vm/server-cache-test.sh).
"""

import os
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(REPO, "server"), os.path.join(REPO, "system/usr/lib/goldfish")]
import goldfish_cache as gc  # noqa: E402

FP_A, FP_B = "a" * 64, "b" * 64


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


class DeviceSideTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        for name, value in (("ANCHORS", "anchors"), ("CERTS_D", "certs.d"),
                            ("REGISTRIES_CONF", "registries.conf.d/50-goldfish-cache.conf")):
            patch = mock.patch.object(gc, name, os.path.join(self.dir, value))
            patch.start()
            self.addCleanup(patch.stop)
        run = mock.patch.object(gc.subprocess, "run")
        self.run_mock = run.start()
        self.addCleanup(run.stop)

    def caches(self):
        return [{"name": "r21-01", "address": "r21-01.local", "room": "r21", "fingerprint": FP_B, "certificate": "B"},
                {"name": "r12-03", "address": "r12-03.local", "room": "r12", "fingerprint": FP_A, "certificate": "A"},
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
        self.assertEqual(open(os.path.join(gc.CERTS_D, "r21-01.local:47111", "ca.crt")).read(), "B")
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
            "[p11-kit-object-v1]\nclass: certificate\ncertificate-category: authority\ntrusted: true\nB"))
        self.assertEqual(sorted(os.listdir(gc.CERTS_D)), ["other.example:5000", "r21-01.local:47111"])
        # None left: no mirrors.
        gc.apply_trust([], "ghcr.io", "wi-wissen/goldfish-os", log=lambda _t: None)
        self.assertFalse(os.path.exists(gc.REGISTRIES_CONF))
        self.assertEqual(os.listdir(gc.ANCHORS), [])

    def test_clean_entry(self):
        self.assertEqual(gc.clean_entry({"name": "r21-01", "address": "r21-01.local", "fingerprint": FP_A.upper(),
                                         "room": "R21"})["room"], "r21")
        self.assertIsNone(gc.clean_entry({"name": "x", "address": "x", "fingerprint": "12", "room": ""}))
        self.assertIsNone(gc.clean_entry({"name": "x", "address": "", "fingerprint": FP_A, "room": ""}))
        self.assertIsNone(gc.clean_entry({"name": 1, "address": "x", "fingerprint": FP_A, "room": ""}))


class ConfigurationTest(unittest.TestCase):
    def test_nginx_and_zot(self):
        state = tempfile.mkdtemp()
        with mock.patch.object(gc, "CACHE_STATE", state + "/cache"), \
                mock.patch.object(gc, "CACHE_DATA", state + "/data"), \
                mock.patch.object(gc, "APPS_DATA", state + "/data/apps"), \
                mock.patch.object(gc, "IMAGE_DATA", state + "/data/image"), \
                mock.patch.object(gc.os, "chown"):
            self.assertTrue(gc.write_configs(os.path.join(REPO, "server", "cache")))
            self.assertFalse(gc.write_configs(os.path.join(REPO, "server", "cache")))
            nginx = open(state + "/cache/nginx.conf").read()
        self.assertNotRegex(nginx, r"@[A-Z_]+@")
        self.assertIn("listen 47111 ssl;", nginx)
        self.assertIn("proxy_pass $origin$path$is_args$args;", nginx)
        self.assertIn("set $origin https://dl.flathub.org/repo/;", nginx)
        self.assertIn("proxy_ssl_verify on;", nginx)
        self.assertIn("proxy_cache off;", nginx)


if __name__ == "__main__":
    unittest.main()
