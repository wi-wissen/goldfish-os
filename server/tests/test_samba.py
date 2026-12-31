#!/usr/bin/python3
"""Samba with the options the school server gives it (goldfish_accounts
.Store.samba_config), against a real smbd of this computer: without signing
in nothing shows the names of accounts, groups or shares.

    python3 server/tests/test_samba.py

Needs root, smbd, smbclient, rpcclient (packages samba, smbclient) and
unshare; skipped without them. Everything runs in network and mount
namespaces of its own (port 445 of nobody else, /etc/passwd and /etc/group
only covered there). The options become a smb.conf here, in the container
sambacc writes them to Samba's registry; the VM test asks the real
container (.github/test-vm/server-accounts-test.sh, check 16b).
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE)]
import goldfish_accounts as ga  # noqa: E402

INSIDE = "GOLDFISH_TEST_SAMBA_INSIDE"
TOOLS = ("smbd", "smbclient", "rpcclient", "pdbedit", "smbstatus", "unshare", "mount", "ip")
PASSWORD = "geheim-123"


def run(*command, **kwargs):
    return subprocess.run(command, capture_output=True, text=True, timeout=60, **kwargs)


def usable():
    return os.geteuid() == 0 and all(shutil.which(t) for t in TOOLS) \
        and run("unshare", "--mount", "--net", "true").returncode == 0


class Smbd:
    """One smbd with the options of CONFIG (sambacc's form), its state in a
    temporary folder, MORE: further global options."""

    def __init__(self, store, more=None):
        self.dir = tempfile.mkdtemp()
        config = store.samba_config()
        options = dict(config["globals"]["goldfish"]["options"])
        options.update({"log file": f"{self.dir}/log", "passdb backend": f"tdbsam:{self.dir}/passdb.tdb",
                        **{f"{d} directory": f"{self.dir}/{n}" for d, n in
                           (("private", "private"), ("lock", "lock"), ("state", "state"), ("cache", "cache"),
                            ("pid", "pid"), ("ncalrpc", "ncalrpc"))}}, **(more or {}))
        options["ncalrpc dir"] = options.pop("ncalrpc directory")
        for name in ("private", "lock", "state", "cache", "pid", "ncalrpc"):
            os.mkdir(f"{self.dir}/{name}", 0o755)
        os.chmod(self.dir, 0o755)
        os.chmod(f"{self.dir}/private", 0o700)
        lines = ["[global]", f"netbios name = {config['configs']['goldfish']['instance_name']}"]
        lines += [f"{k} = {v}" for k, v in options.items()]
        for name, share in config["shares"].items():
            lines += [f"[{name}]"] + [f"{k} = {v}".replace("/data/", store.data_dir + "/")
                                      for k, v in share["options"].items()]
        self.conf = f"{self.dir}/smb.conf"
        with open(self.conf, "w") as f:
            f.write("\n".join(lines) + "\n")
        # The accounts as sambacc brings them in: by their NT hash.
        with open(f"{self.dir}/smbpasswd", "w") as f:
            for user in config["users"]["all_entries"]:
                f.write(f"{user['name']}:{user['uid']}:{'X' * 32}:{user['nt_hash']}:[U          ]:"
                        f"LCT-{int(time.time()):08X}:\n")
        done = run("pdbedit", "-s", self.conf, "-i", f"smbpasswd:{self.dir}/smbpasswd", "-e",
                   f"tdbsam:{self.dir}/passdb.tdb")
        assert done.returncode == 0, done.stdout + done.stderr
        self.log = open(f"{self.dir}/out", "w")
        self.process = subprocess.Popen(["smbd", "--foreground", "--debug-stdout",
                                         "-s", self.conf], stdout=self.log, stderr=self.log, stdin=subprocess.DEVNULL)
        for _ in range(100):
            if "LISTEN" in run("sh", "-c", "grep -q ':01BD 00000000:0000 0A' /proc/net/tcp && echo LISTEN").stdout:
                return
            time.sleep(0.05)
        with open(f"{self.dir}/out") as f:
            raise AssertionError(f.read())

    def stop(self):
        self.process.terminate()
        self.process.wait()
        self.log.close()
        shutil.rmtree(self.dir)


@unittest.skipUnless(INSIDE in os.environ, "run as root with smbd, smbclient and rpcclient")
class RealSamba(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        os.chmod(cls.dir, 0o755)
        cls.store = ga.Store(cls.dir + "/accounts.json", cls.dir + "/data")
        with mock.patch.object(ga, "first_password", return_value="Apfel"):
            group = cls.store.new_group("7a", "class")
            pupil = cls.store.new_account("Paula", "Beispiel", "pupil", [group["id"]])
            teacher = cls.store.new_account("Konrad", "Beispiel", "teacher", [group["id"]])
        for account in (pupil, teacher):
            cls.store.set_password(account, PASSWORD)
        config = cls.store.samba_config()
        # The accounts and groups for this mount namespace only.
        for path, entries in (("/etc/passwd", [f"{u['name']}:x:{u['uid']}:{u['gid']}::/nonexistent:/sbin/nologin"
                                               for u in config["users"]["all_entries"]]),
                              ("/etc/group", [f"{g['name']}:x:{g['gid']}:{','.join(g['members'])}"
                                              for g in config["groups"]["all_entries"]])):
            with open(path) as f:
                text = f.read()
            own = cls.dir + "/" + os.path.basename(path)
            with open(own, "w") as f:
                f.write(text.rstrip("\n") + "\n" + "\n".join(entries) + "\n")
            subprocess.run(["mount", "--bind", own, path], check=True)
        cls.store.ensure_folders()
        cls.names = ("paula.beispiel", "konrad.beispiel", "gf-lehrer", "gf-7a", "7a", "schule")

    @classmethod
    def tearDownClass(cls):
        for path in ("/etc/passwd", "/etc/group"):
            subprocess.run(["umount", path], check=True)
        shutil.rmtree(cls.dir)

    def smbd(self, more=None):
        server = Smbd(self.store, more)
        self.addCleanup(server.stop)
        return server

    @staticmethod
    def client(share, commands, *options, user="paula.beispiel", password=PASSWORD):
        done = run("smbclient", f"//127.0.0.1/{share}", "-s", "/dev/null", "-U", f"{user}%{password}", *options,
                   "-c", commands)
        return done.returncode, done.stdout + done.stderr

    @staticmethod
    def anonymous():
        """Everything asked without signing in."""
        text = ""
        for command in ("enumdomusers", "querydispinfo", "enumdomgroups", "enumalsgroups domain", "netshareenumall",
                        "netshareenum", "lookupnames paula.beispiel", "lookupsids S-1-22-1-200000 S-1-22-2-300100",
                        "queryuser 1000", "querydominfo", "getdompwinfo", "lsaquery"):
            done = run("rpcclient", "-s", "/dev/null", "-U", "%", "-c", command, "127.0.0.1")
            text += f"$ {command}\n{done.stdout}{done.stderr}"
        for arguments in (("-N", "-L"), ("-U", "guest%", "-L"), ("-U", "niemand%falsch", "-L")):
            done = run("smbclient", "-s", "/dev/null", *arguments, "//127.0.0.1")
            text += f"$ smbclient {arguments}\n{done.stdout}{done.stderr}"
        return text

    def answers(self, text):
        """The names in the answers (without the commands, which name one)."""
        lines = [line for line in text.splitlines() if not line.startswith("$ ")]
        return [n for n in self.names if any(f"[{n}]" in line or line.strip().startswith(n + " ")
                                             or f"\\{n} " in line or f"name: {n}" in line or f"Account: {n}" in line
                                             for line in lines)]

    def test_no_names_without_signing_in(self):
        self.smbd()
        text = self.anonymous()
        self.assertEqual(self.answers(text), [], text)
        self.assertNotIn("Domain Name:", text)
        # Signed in, the own folder, the class and the school folder are there.
        for share in ("paula.beispiel", "7a", "schule"):
            status, out = self.client(share, "ls")
            self.assertEqual(status, 0, out)
        status, out = self.client("konrad.beispiel", "ls")
        self.assertNotEqual(status, 0, out)

    def test_the_questions_would_find_them(self):
        """The same questions to a Samba that answers everybody find the names."""
        self.smbd({"restrict anonymous": "0"})
        text = self.anonymous()
        for name in ("paula.beispiel", "konrad.beispiel", "7a", "schule"):
            self.assertIn(name, self.answers(text), text)


if __name__ == "__main__":
    if INSIDE not in os.environ and usable():
        os.execvpe("unshare", ["unshare", "--mount", "--net", "--propagation", "private", "sh", "-c",
                               'ip link set lo up && exec "$@"', "sh", sys.executable, os.path.abspath(__file__),
                               *sys.argv[1:]], dict(os.environ, **{INSIDE: "1"}))
    unittest.main()
