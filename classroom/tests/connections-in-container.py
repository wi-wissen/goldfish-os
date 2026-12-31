"""Runs inside the container of connections-test.sh. Every address in
127.0.0.0/8 is another peer for systemd, so one machine plays all of them."""

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time

SRC = "/src/classroom"
sys.path[:0] = [SRC, "/usr/lib/goldfish"]
import goldfish_classroom as gc  # noqa: E402

UNIT = "goldfish-classroom-ssh.socket"
TEACHER = "127.0.9.1"
failed = []


def check(ok, text):
    print(("PASS: " if ok else "FAIL: ") + text, flush=True)
    if not ok:
        failed.append(text)


def run(*command):
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def setup():
    os.umask(0o022)
    for unit in (UNIT, "goldfish-classroom-ssh@.service"):
        shutil.copy(f"{SRC}/system/{unit}", "/etc/systemd/system/" + unit)
    shutil.copy(SRC + "/system/sshd_config", "/usr/share/goldfish-classroom/sshd_config")
    os.makedirs("/etc/goldfish/config", exist_ok=True)
    run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", "/tmp/school")
    with open("/tmp/school") as f:
        private = f.read()
    for name, data in (("classroom", {"version": 1, "private_key": private}),
                       ("device", {"version": 1, "room": "r204", "number": "07"}),
                       ("rooms", {"version": 1, "rooms": [{"name": "r204"}]})):
        with open(f"/etc/goldfish/config/{name}.json", "w") as f:
            json.dump(data, f)
        os.chmod(f"/etc/goldfish/config/{name}.json", 0o600)
    run("systemctl", "daemon-reload")
    run("systemctl", "start", "goldfish-classroom-prepare.service")
    # The stand-in for goldfish-classroomd: says a line and keeps the connection.
    for path in (gc.CONTROL_SOCKET, gc.VIEW_SOCKET):
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(path)
        os.chmod(path, 0o666)
        listener.listen(100)
        threading.Thread(target=serve, args=(listener,), daemon=True).start()
    run("systemctl", "start", UNIT)


held = []


def serve(listener):
    while True:
        connection, _ = listener.accept()
        connection.sendall(b'{"type":"state"}\n')
        held.append(connection)


def teacher(*command):
    """An SSH connection of the controlling device: (process, seconds until its first answer or None)."""
    start = time.monotonic()
    process = subprocess.Popen(
        ["ssh", "-F", "none", "-T", "-i", "/tmp/school", "-b", TEACHER, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
         "-o", f"UserKnownHostsFile={gc.KNOWN_HOSTS}", "-o", "StrictHostKeyChecking=yes", "-o", "HostKeyAlias=r204-07",
         "-o", "ConnectTimeout=5", "-o", "LogLevel=ERROR", "-p", str(gc.SSH_PORT), "-l", gc.SSH_USER, "127.0.0.1", *command],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    line = process.stdout.readline()
    if not line:
        print("   ssh:", process.stderr.read().decode().strip()[-200:])
    return process, time.monotonic() - start if line else None


def stranger(address, count):
    """COUNT connections from ADDRESS that say nothing; those the device keeps."""
    sockets = []
    for _ in range(count):
        s = socket.socket()
        s.bind((address, 0))
        s.settimeout(10)
        s.connect(("127.0.0.1", gc.SSH_PORT))
        sockets.append(s)
    return sockets


def is_open(s):
    """Whether the device greets with SSH and does not hang up."""
    try:
        return s.recv(100).startswith(b"SSH-")
    except OSError:
        return False


def ended_after(s, start):
    s.settimeout(40)
    try:
        while s.recv(100):
            pass
    except TimeoutError:
        return None
    except OSError:
        pass
    return time.monotonic() - start


def main():
    setup()
    process, seconds = teacher()
    check(seconds is not None, "the controlling device connects")
    process.kill()
    process.wait()

    one = stranger("127.0.1.1", 20)
    kept = sum(is_open(s) for s in one)
    check(kept == 4, f"of 20 connections from one address {kept} are kept")
    crowd = [s for i in range(2, 12) for s in stranger(f"127.0.1.{i}", 4)]
    start = time.monotonic()
    check(all(is_open(s) for s in crowd), "ten more addresses hold four each")

    links = [teacher(), teacher("view", "control"), teacher("view", "show")]
    times = [t for _p, t in links]
    check(None not in times, f"overview, large view and show connect all the same, in {times} s")
    # Another mode of the large view: the old connection is ended and the new one begins at once.
    refused = 0
    for number in range(30):
        links[1][0].terminate()
        links[1] = teacher("view", "control" if number % 2 else "watch")
        refused += links[1][1] is None
    check(refused == 0, f"changing the large view 30 times: {refused} refused")
    pss = 0
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/comm") as f:
                if not f.read().startswith("sshd"):
                    continue
            with open(f"/proc/{pid}/smaps_rollup") as f:
                pss += int(f.read().split("Pss:")[1].split()[0])
        except (OSError, IndexError):
            pass
    print(f"   memory of all sshd: {pss // 1024} MB")
    # LoginGraceTime, and sshd adds up to 4 seconds by chance.
    longest = max((ended_after(s, start) or 99) for s in crowd)
    check(longest <= 16, f"who does not sign in is gone after {longest:.0f} s")
    check(all(p.poll() is None for p, _t in links), "the signed-in connections stay")
    check(run("systemctl", "is-active", UNIT).strip() == "active", "the socket still listens")
    return 1 if failed else 0


sys.exit(main())
