#!/usr/bin/python3
"""Unit tests of the teacher permission and power control of the school
server (stage S5, server/goldfish_server_classroom.py), without a VM:
ssh-keygen signs with a key made here, and, where sshd is installed, an
sshd with the pupil side's configuration (classroom/system/sshd_config, the
authorized_keys lines goldfish-classroom-prepare writes) accepts a valid
teacher certificate and refuses an expired one, one with another principal,
one of another authority and a plain key that is not the school's.

    python3 -m unittest server/tests/test_classroom.py   (or pytest)

The VM test does the rest (.github/test-vm/server-s5-test.sh).
"""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(REPO, "server"), os.path.join(REPO, "classroom"),
                os.path.join(REPO, "system/usr/lib/goldfish")]
import goldfish_classroom as gc  # noqa: E402
import goldfish_server_classroom as gsc  # noqa: E402

SSHD = shutil.which("sshd") or ("/usr/sbin/sshd" if os.path.exists("/usr/sbin/sshd") else None)


def keygen(path):
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", path], check=True)
    with open(path + ".pub", encoding="ascii") as f:
        return " ".join(f.read().split()[:2])


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ca_path = os.path.join(self.tmp, "school")
        self.ca_public = keygen(self.ca_path)
        with open(self.ca_path, encoding="ascii") as f:
            self.ca = f.read()
        patches = [mock.patch.object(gsc, "WORK_DIR", os.path.join(self.tmp, "work")),
                   mock.patch.object(gsc, "school_key", lambda: self.ca)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="ascii") as f:
            f.write(text + "\n")
        return path


class SigningTest(Base):
    def test_valid_public(self):
        public = keygen(os.path.join(self.tmp, "k"))
        self.assertEqual(gsc.valid_public(public + " comment"), public)
        for wrong in ("", "ssh-rsa AAAA", public[:-4], "ssh-ed25519 " + "A" * 68, public + "x",
                      "ssh-ed25519 -oProxyCommand=x"):
            self.assertIsNone(gsc.valid_public(wrong), wrong)

    def test_user_certificate_until_midnight(self):
        public = keygen(os.path.join(self.tmp, "teacher"))
        certificate, until = gsc.user_certificate(public, "dora on r12-02")
        info = gsc.certificate_info(self.write("teacher-cert.pub", certificate))
        self.assertEqual(info["principals"], [gc.CERT_PRINCIPAL])
        self.assertEqual(info["valid_before"], gsc.next_midnight())
        self.assertTrue(until.startswith(gsc.next_midnight().strftime("%Y-%m-%dT00:00:00")))
        out = subprocess.run(["ssh-keygen", "-L", "-f", os.path.join(self.tmp, "teacher-cert.pub")],
                             capture_output=True, text=True).stdout
        self.assertIn("ED25519-CERT", out)
        self.assertIn("Extensions: (none)", out)

    def test_no_key(self):
        with mock.patch.object(gsc, "school_key", lambda: None):
            self.assertIsNone(gsc.user_certificate(keygen(os.path.join(self.tmp, "u")), "x"))

    def test_signing_leaves_no_key(self):
        gsc.user_certificate(keygen(os.path.join(self.tmp, "u")), "x")
        self.assertEqual(os.listdir(os.path.join(self.tmp, "work")), [])


class NetworkTest(unittest.TestCase):
    def test_local_address(self):
        import ipaddress
        networks = [ipaddress.ip_network("192.168.77.0/24")]
        self.assertEqual(gsc.local_address({"ip_addresses": "10.0.0.5 192.168.77.13"}, networks), "192.168.77.13")
        self.assertIsNone(gsc.local_address({"ip_addresses": "192.168.78.13 fe80::1"}, networks))
        self.assertIsNone(gsc.local_address({}, networks))

    def test_power_only_local(self):
        with mock.patch.object(gsc, "own_networks", lambda: []):
            self.assertEqual(gsc.power([{"name": "r12-03", "ip_addresses": "192.168.77.13"}], "reboot"),
                             {"r12-03": "not_local"})


class DeviceSideTest(Base):
    """grant, revoke, expire with the paths in a temporary folder."""

    def setUp(self):
        super().setUp()
        run = os.path.join(self.tmp, "run")
        os.makedirs(run)
        paths = {"TEACHER_DIR": run + "/teacher", "TEACHER_KEY": run + "/teacher/key",
                 "TEACHER_CERT": run + "/teacher/key-cert.pub", "SESSION_TEACHER_RULE": run + "/polkit/09.rules",
                 "RUN_DIR": run + "/classroom", "KEY": run + "/classroom/key",
                 "TEACHER_MARK": run + "/classroom/teacher", "KNOWN_HOSTS": run + "/classroom/known_hosts"}
        os.makedirs(paths["RUN_DIR"])
        # Every device with classroom.json; the usable key (KEY) only on a
        # teacher PC and the school server.
        with open(paths["KNOWN_HOSTS"], "w", encoding="ascii") as f:
            f.write("@cert-authority * key")
        for name, value in paths.items():
            patch = mock.patch.object(gc, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.calls = []

    def server(self, status=200, until=None):
        def call(path, body):
            self.calls.append((path, body))
            if status != 200:
                return status, {"error": "x"}
            certificate = gsc.sign(body["public_key"], "t", gc.CERT_PRINCIPAL,
                                   valid_before=until or gsc.next_midnight())
            return 200, {"certificate": certificate, "valid_before": "midnight"}
        return call

    def test_grant_and_revoke(self):
        # Without a permission: only with the admin password, which
        # goldfish-classroom-unlock hands over as an open file.
        self.assertIsNone(gc.identity())
        self.assertTrue(gc.needs_password())
        with mock.patch.dict(os.environ, {gc.KEY_FD: "7"}):
            self.assertEqual(gc.identity(), (f"/proc/{os.getpid()}/fd/7", None))
        self.assertTrue(gsc.grant(self.server(), session="s"))
        self.assertEqual(self.calls[0][0], "/v1/classroom/certificate")
        self.assertEqual(self.calls[0][1]["session"], "s")
        self.assertEqual(oct(os.stat(gc.TEACHER_DIR).st_mode & 0o777), "0o700")
        self.assertEqual(gc.identity(), (gc.TEACHER_KEY, gc.TEACHER_CERT))
        with open(gc.SESSION_TEACHER_RULE, encoding="utf-8") as f:
            self.assertIn("polkit.Result.YES", f.read())
        self.assertTrue(gsc.holds_permission())
        self.assertFalse(gc.needs_password())
        # A teacher PC always uses the school's key.
        with open(gc.TEACHER_MARK, "w", encoding="ascii") as f:
            f.write("teacher")
        self.assertIsNone(gc.identity())       # its key waits for the password
        self.assertTrue(gc.needs_password())
        with open(gc.KEY, "w", encoding="ascii") as f:
            f.write("key")
        self.assertEqual(gc.identity(), (gc.KEY, None))
        self.assertFalse(gc.needs_password())
        os.remove(gc.TEACHER_MARK)
        gsc.revoke()
        for path in (gc.TEACHER_DIR, gc.SESSION_TEACHER_RULE):
            self.assertFalse(os.path.lexists(path), path)
        # The school server has the key too, but nobody opens Klassenraum
        # there without the password.
        self.assertIsNone(gc.identity())
        self.assertTrue(gc.needs_password())

    def test_revoke_ends_the_helper(self):
        """The root helper of Klassenraum is gone after revoke(), also one that no longer reacts."""
        libexec = os.path.join(self.tmp, "libexec")
        os.makedirs(libexec)
        with open(libexec + "/goldfish-classroom-link", "w") as f:
            f.write("import signal, sys, time\n"
                    "signal.signal(signal.SIGTERM, signal.SIG_IGN if sys.argv[1] == 'hangs' else signal.SIG_DFL)\n"
                    "print('ready', flush=True)\ntime.sleep(60)\n")
        for how, least, most in (("ends", 0, 1.5), ("hangs", 2, 4)):
            with mock.patch.object(gc, "LIBEXEC", libexec):
                helper = subprocess.Popen(["/usr/bin/python3", "-I", libexec + "/goldfish-classroom-link", how],
                                          stdout=subprocess.PIPE)
                self.addCleanup(helper.stdout.close)
                self.addCleanup(helper.kill)
                helper.stdout.readline()
                os.makedirs(gc.TEACHER_DIR, exist_ok=True)
                start = time.monotonic()
                gsc.revoke()
                seconds = time.monotonic() - start
                self.assertIsNotNone(helper.wait(1), how)
                self.assertTrue(least <= seconds <= most, (how, seconds))

    def test_refused(self):
        for status in (401, 403, 404):
            self.assertFalse(gsc.grant(self.server(status), session="s"))
            self.assertFalse(os.path.exists(gc.TEACHER_DIR))
            self.assertFalse(os.path.exists(gc.SESSION_TEACHER_RULE))

    def test_expire(self):
        self.assertTrue(gsc.grant(self.server(until=datetime.now() + timedelta(minutes=10)), session="s"))
        self.assertFalse(gsc.expire())
        self.assertTrue(gsc.expire(now=datetime.now() + timedelta(minutes=11)))
        self.assertFalse(os.path.exists(gc.TEACHER_DIR))
        self.assertFalse(os.path.exists(gc.SESSION_TEACHER_RULE))


@unittest.skipUnless(SSHD and os.geteuid() == 0, "needs sshd and root")
class PupilSideTest(Base):
    """The pupil side's sshd configuration with prepare's authorized_keys."""

    def setUp(self):
        super().setUp()
        host = os.path.join(self.tmp, "host")
        keygen(host)
        auth = self.write("authorized_keys", f"restrict {self.ca_public}\n"
                          f'cert-authority,restrict,principals="{gc.CERT_PRINCIPAL}" {self.ca_public}')
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        with open(os.path.join(REPO, "classroom/system/sshd_config"), encoding="utf-8") as f:
            lines = [line for line in f.read().splitlines()
                     if not line.startswith(("HostKey", "HostCertificate", "AuthorizedKeysFile", "AllowUsers",
                                             "ForceCommand", "UsePAM", "PAMServiceName", "SyslogFacility",
                                             "PermitRootLogin"))]
        lines += [f"HostKey {host}", f"AuthorizedKeysFile {auth}", "AllowUsers root", "ForceCommand echo accepted",
                  "UsePAM no", "StrictModes no", f"PidFile {self.tmp}/sshd.pid", "PermitRootLogin yes"]
        self.config = self.write("sshd_config", "\n".join(lines))
        os.makedirs("/run/sshd", exist_ok=True)
        self.log = os.path.join(self.tmp, "sshd.log")
        self.sshd = subprocess.Popen([SSHD, "-D", "-e", "-f", self.config, "-p", str(self.port),
                                      "-o", "ListenAddress=127.0.0.1"], stderr=subprocess.DEVNULL)
        self.addCleanup(self.sshd.kill)
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", self.port), 0.2).close()
                break
            except OSError:
                import time
                time.sleep(0.1)

    def connect(self, key, certificate=None):
        command = ["ssh", "-F", "none", "-T", "-i", key, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
                   "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
                   "-p", str(self.port), "root@127.0.0.1"]
        if certificate:
            command[6:6] = ["-o", f"CertificateFile={certificate}"]
        result = subprocess.run(command, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
        return result.stdout.strip() == "accepted"

    def teacher(self, name, **sign):
        key = os.path.join(self.tmp, name)
        public = keygen(key)
        certificate = gsc.sign(public, name, sign.pop("principal", gc.CERT_PRINCIPAL), **sign)
        return key, self.write(name + "-cert.pub", certificate)

    def test_certificates(self):
        self.assertTrue(self.connect(self.ca_path), "the school's key itself")
        key, cert = self.teacher("valid", valid_before=gsc.next_midnight())
        self.assertTrue(self.connect(key, cert), "a valid teacher certificate")
        bare = os.path.join(self.tmp, "bare")   # ssh would load KEY-cert.pub by itself
        shutil.copy(key, bare)
        self.assertFalse(self.connect(bare), "the throw-away key without its certificate")
        key, cert = self.teacher("expired", valid_before=datetime.now() - timedelta(minutes=1))
        self.assertFalse(self.connect(key, cert), "an expired certificate")
        key, cert = self.teacher("principal", principal="someone", valid_before=gsc.next_midnight())
        self.assertFalse(self.connect(key, cert), "another principal")
        other = os.path.join(self.tmp, "other-ca")
        keygen(other)
        with open(other, encoding="ascii") as f:
            other_key = f.read()
        key, cert = self.teacher("foreign", valid_before=gsc.next_midnight(), key=other_key)
        self.assertFalse(self.connect(key, cert), "a certificate of another authority")

    def test_teacher_pc_power_only(self):
        # prepare's authorized_keys of a teacher PC paired with a school server
        self.write("authorized_keys", f'cert-authority,restrict,principals="{gc.POWER_PRINCIPAL}" {self.ca_public}')
        key, cert = self.teacher("power", principal=gc.POWER_PRINCIPAL,
                                 valid_before=datetime.now() + timedelta(minutes=10))
        self.assertTrue(self.connect(key, cert), "the school server's power certificate")
        key, cert = self.teacher("lehrer", valid_before=gsc.next_midnight())
        self.assertFalse(self.connect(key, cert), "a teacher permission")
        self.assertFalse(self.connect(self.ca_path), "the school's key without a certificate")
        # what classroom_command does: the school's key with a power certificate of itself
        power = self.write("ca-power-cert.pub", gsc.sign(self.ca_public, "power", gc.POWER_PRINCIPAL,
                                                         valid_before=datetime.now() + timedelta(minutes=10)))
        self.assertTrue(self.connect(self.ca_path, power), "the server's own key with its power certificate")


if __name__ == "__main__":
    unittest.main()
