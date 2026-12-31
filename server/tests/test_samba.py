#!/usr/bin/python3
"""Samba with the options the school server gives it (goldfish_accounts
.Store.samba_config), against a real smbd of this computer: without signing
in nothing shows the names of accounts, groups or shares, and nothing but
SMB 3.1.1, encrypted and signed, gets in.

    python3 server/tests/test_samba.py

Needs root, smbd, smbclient, rpcclient (packages samba, smbclient) and
unshare; skipped without them. Everything runs in network and mount
namespaces of its own (port 445 of nobody else, /etc/passwd and /etc/group
only covered there). The options become a smb.conf here, in the container
sambacc writes them to Samba's registry; the VM test asks the real
container (.github/test-vm/server-accounts-test.sh, check 16b).
"""

import json
import os
import shutil
import socket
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
        # Also without the encryption, which turns the anonymous away too.
        server = Smbd(self.store, {"server smb encrypt": "default"})
        text = self.anonymous()
        server.stop()
        self.assertEqual(self.answers(text), [], text)
        self.assertNotIn("Domain Name:", text)
        self.smbd()
        text = self.anonymous()
        self.assertEqual(self.answers(text), [], text)
        # Signed in, the own folder, the class and the school folder are there.
        for share in ("paula.beispiel", "7a", "schule"):
            status, out = self.client(share, "ls")
            self.assertEqual(status, 0, out)
        status, out = self.client("konrad.beispiel", "ls")
        self.assertNotEqual(status, 0, out)

    def test_the_questions_would_find_them(self):
        """The same questions to a Samba that answers everybody find the names."""
        self.smbd({"restrict anonymous": "0", "server smb encrypt": "default"})
        text = self.anonymous()
        for name in ("paula.beispiel", "konrad.beispiel", "7a", "schule"):
            self.assertIn(name, self.answers(text), text)

    def test_only_encrypted_smb_311(self):
        server = self.smbd()
        with open(self.dir + "/Aufsatz.txt", "w") as f:
            f.write("Streng geheimer Aufsatz")
        # Signed in and at work: SMB 3.1.1, encrypted and signed.
        status, out = self.client("7a", f"put {self.dir}/Aufsatz.txt Aufsatz.txt; get Aufsatz.txt {self.dir}/zurueck")
        self.assertEqual(status, 0, out)
        with open(self.dir + "/zurueck") as f:
            self.assertEqual(f.read(), "Streng geheimer Aufsatz")
        client = subprocess.Popen(["smbclient", "//127.0.0.1/7a", "-s", "/dev/null", "-U",
                                   f"paula.beispiel%{PASSWORD}"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
        for _ in range(50):
            sessions = list(json.loads(run("smbstatus", "-s", server.conf, "--json").stdout)["sessions"].values())
            if [x["username"] for x in sessions] == ["paula.beispiel"]:
                break
            time.sleep(0.05)
        client.communicate(b"")
        self.assertEqual([s["session_dialect"] for s in sessions], ["SMB3_11"])
        self.assertEqual([s["encryption"]["degree"] for s in sessions], ["full"], sessions)
        # Older dialects get nothing.
        for dialect in ("SMB3_02", "SMB3_00", "SMB2_10", "NT1"):
            status, out = self.client("7a", "ls", "--option=client min protocol=NT1", "-m", dialect)
            self.assertNotEqual(status, 0, (dialect, out))
            self.assertNotIn("Aufsatz", out)
            self.assertIn("NT_STATUS_", out, dialect)

    def test_end_connections(self):
        """A changed password ends the drives on other devices, not those on the device it was changed on."""
        sys.path[:0] = [os.path.join(os.path.dirname(ga.__file__), "../classroom")]
        import goldfish_server_accounts as gsa
        server = self.smbd()
        subprocess.run(["ip", "address", "add", "10.9.9.1/32", "dev", "lo"], check=True)
        self.addCleanup(subprocess.run, ["ip", "address", "del", "10.9.9.1/32", "dev", "lo"])
        clients = {}
        for user, address in (("paula.beispiel", "127.0.0.1"), ("paula.beispiel", "10.9.9.1"), ("konrad.beispiel", "10.9.9.1")):
            clients[user, address] = subprocess.Popen(
                ["smbclient", f"//{address}/schule", "-s", "/dev/null", "-U", f"{user}%{PASSWORD}"],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def signed_in():
            sessions = json.loads(run("smbstatus", "-s", server.conf, "--processes", "--json").stdout).get("sessions", {})
            return sorted((s["username"], s["remote_machine"]) for s in sessions.values())

        def until(wanted):
            for _ in range(100):
                if signed_in() == sorted(wanted):
                    break
                time.sleep(0.05)
            self.assertEqual(signed_in(), sorted(wanted))
        until(clients)
        samba = gsa.Samba(self.store)
        samba.run = lambda args: run(*args[3:4], "-s", server.conf, *args[4:]) if args[3] == "smbstatus" else run(*args[3:])
        samba.end_connections("paula.beispiel", {"10.9.9.1"})
        until([key for key in clients if key != ("paula.beispiel", "127.0.0.1")])
        samba.end_connections("paula.beispiel")
        until([("konrad.beispiel", "10.9.9.1")])
        for client in clients.values():
            client.communicate(b"")

    def on_the_wire(self):
        """What the network carries while a client that asks for no encryption writes and reads a file."""
        with open(self.dir + "/Aufsatz.txt", "w") as f:
            f.write("Streng geheimer Aufsatz")
        with socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as wire:
            wire.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 24)
            wire.bind(("lo", 0))
            wire.setblocking(False)
            status, out = self.client("7a", f"put {self.dir}/Aufsatz.txt Aufsatz.txt; get Aufsatz.txt {self.dir}/zurueck",
                                      "--client-protection=off")
            self.assertEqual(status, 0, out)
            data = b""
            while True:
                try:
                    data += wire.recv(1 << 17)
                except BlockingIOError:
                    return data

    def test_nothing_readable_on_the_wire(self):
        server = Smbd(self.store, {"server smb encrypt": "default"})
        data = self.on_the_wire()
        server.stop()
        self.assertIn(b"geheimer Aufsatz", data)   # what the server's option prevents
        self.smbd()
        data = self.on_the_wire()
        self.assertGreater(len(data), 5000)
        for text in ("geheimer Aufsatz", "Aufsatz.txt"):
            self.assertNotIn(text.encode(), data)
            self.assertNotIn(text.encode("utf-16-le"), data)


if __name__ == "__main__":
    if INSIDE not in os.environ and usable():
        os.execvpe("unshare", ["unshare", "--mount", "--net", "--propagation", "private", "sh", "-c",
                               'ip link set lo up && exec "$@"', "sh", sys.executable, os.path.abspath(__file__),
                               *sys.argv[1:]], dict(os.environ, **{INSIDE: "1"}))
    unittest.main()
