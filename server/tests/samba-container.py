#!/usr/bin/python3
"""The real Samba container (server/containers.list) with the configuration
goldfish-server writes for it (sambacc), without a VM: no names without
signing in, only SMB 3.1.1, encrypted and signed, a new password, a reset,
and which connections end.

    sudo python3 server/tests/samba-container.py [IMAGE]       (docker or podman;
                                          without IMAGE skopeo asks for the newest)

The container has a network of its own; the clients (smbclient, rpcclient,
ip) run on this machine in that network. test_samba.py asks the same
questions to a Samba of this machine. Prints PASS or FAIL lines."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.dont_write_bytecode = True
sys.path[:0] = [HERE, os.path.join(REPO, "server"), os.path.join(REPO, "classroom"),
                os.path.join(REPO, "system/usr/lib/goldfish")]
import goldfish_accounts as ga  # noqa: E402
import goldfish_server_accounts as gsa  # noqa: E402
import test_samba as ts  # noqa: E402

ENGINE = shutil.which("podman") or shutil.which("docker")
NEW = "anderes-456"
failed = []


def check(ok, text, detail=""):
    print(("PASS: " if ok else "FAIL: ") + text, flush=True)
    if not ok:
        failed.append(text)
        print("  ", str(detail)[-2000:])


def until(condition, seconds=20):
    end = time.monotonic() + seconds
    while not (result := condition()) and time.monotonic() < end:
        time.sleep(0.2)
    return result


def main():
    work = tempfile.mkdtemp()
    ga.WORDS = os.path.join(REPO, "server/words/nouns-de.txt")
    ga.SAMBA_DIR, ga.SAMBA_CONFIG = work + "/samba", work + "/samba/config.json"
    gsa.CONTAINER = f"goldfish-samba-test-{os.getpid()}"
    store = ga.Store(work + "/accounts.json", work + "/data")
    group = store.new_group("7a", "class")
    pupil = store.new_account("Paula", "Beispiel", "pupil", [group["id"]])
    teacher = store.new_account("Konrad", "Beispiel", "teacher", [group["id"]])
    for account in (pupil, teacher):
        store.set_password(account, ts.PASSWORD)
    store.ensure_folders()
    samba = gsa.Samba(store)
    samba.write_config()
    # The version an image build would take now, or the one named.
    image = sys.argv[1] if len(sys.argv) > 1 else subprocess.run(
        [sys.executable, os.path.join(REPO, "server/newest-containers.py"), "samba"],
        check=True, capture_output=True, text=True).stdout.strip()
    real = gsa.Samba.run
    samba.run = lambda args, **k: real([ENGINE, *args[1:]] if args[0] == "podman" else args, **k)

    def inside(*command):
        return samba.run(["podman", "exec", gsa.CONTAINER, *command])
    # As server/system/goldfish-samba.container, with its capabilities.
    with open(os.path.join(REPO, "server/system/goldfish-samba.container"), encoding="utf-8") as f:
        capabilities = next(line for line in f if line.startswith("AddCapability=")).split("=", 1)[1].split()
    subprocess.run([ENGINE, "run", "-d", "--name", gsa.CONTAINER, "--network", "none",
                    "--security-opt", "no-new-privileges", "--cap-drop", "all",
                    *[f"--cap-add={name}" for name in capabilities],
                    "-v", f"{ga.SAMBA_DIR}:/etc/samba-container:ro", "-v", f"{store.data_dir}:/data",
                    "-e", "SAMBACC_CONFIG=/etc/samba-container/config.json", "-e", "SAMBA_CONTAINER_ID=goldfish", image],
                   check=True, stdout=subprocess.DEVNULL)
    clients = {}
    try:
        with open(f"/proc/{samba.pid()}/ns/net") as f:
            os.setns(f.fileno(), os.CLONE_NEWNET)
        ask = ts.RealSamba("anonymous")     # its questions, not its tests
        ask.dir, ask.names = work, ("paula.beispiel", "konrad.beispiel", "gf-lehrer", "gf-7a", "7a", "schule")
        check(until(lambda: ask.client("schule", "ls")[0] == 0, 40), "signed in, the school folder opens",
              ask.client("schule", "ls")[1] + samba.run(["podman", "logs", gsa.CONTAINER]).stderr)
        print("  ", inside("smbd", "--version").stdout.strip())
        options = inside("testparm", "-s", "-v").stdout
        # testparm shows SMB3_11 by its other name SMB3 (3.0.2 stays SMB3_02).
        wanted = {"restrict anonymous = 2", "server min protocol = SMB3", "server smb encrypt = required",
                  "server signing = required"}
        check(wanted <= {line.strip() for line in options.splitlines()}, "Samba has the options from sambacc", options)

        text = ask.anonymous()
        check("$ smbclient" in text and not ask.answers(text) and "Domain Name:" not in text, "no names without signing in", text)
        for dialect in ("SMB3_02", "SMB3_00", "SMB2_10", "NT1"):
            status, out = ask.client("7a", "ls", "--option=client min protocol=NT1", "-m", dialect)
            check(status != 0 and "NT_STATUS_" in out, f"{dialect} is refused", out)
        data = ask.on_the_wire()
        check(len(data) > 5000 and not any(t.encode(c) in data for t in ("geheimer Aufsatz", "Aufsatz.txt")
                                           for c in ("utf-8", "utf-16-le")), "nothing readable on the wire")
        check(ask.client("konrad.beispiel", "ls")[0] != 0, "another person's folder stays closed")

        subprocess.run(["ip", "address", "add", "10.9.9.1/32", "dev", "lo"], check=True)
        for user, address in (("paula.beispiel", "127.0.0.1"), ("paula.beispiel", "10.9.9.1"), ("konrad.beispiel", "10.9.9.1")):
            clients[user, address] = subprocess.Popen(
                ["smbclient", f"//{address}/schule", "-s", "/dev/null", "-U", f"{user}%{ts.PASSWORD}"],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def sessions():
            return list(json.loads(inside("smbstatus", "--json").stdout).get("sessions", {}).values())

        def places():
            return sorted((s["username"], s["remote_machine"]) for s in sessions())
        check(until(lambda: places() == sorted(clients)), "three connections", places())
        check(all(s["session_dialect"] == "SMB3_11" and s["encryption"]["degree"] == "full" for s in sessions()),
              "all are SMB 3.1.1, fully encrypted", sessions())

        store.set_password(pupil, NEW)
        check(samba.apply(), "a changed password reaches the running container")
        samba.end_connections("paula.beispiel", {"10.9.9.1"})
        check(ask.client("schule", "ls", password=NEW)[0] == 0
              and "LOGON_FAILURE" in ask.client("schule", "ls")[1], "the new password works, the old one not")
        left = sorted(k for k in clients if k != ("paula.beispiel", "127.0.0.1"))
        check(until(lambda: places() == left), "only the connection from the other device ended", places())
        store.reset_password(pupil)
        samba.apply(removed=["paula.beispiel"])
        check("LOGON_FAILURE" in ask.client("schule", "ls", password=NEW)[1], "after a reset nobody signs in")
        check(until(lambda: places() == [("konrad.beispiel", "10.9.9.1")]), "and the account's connections end", places())
    finally:
        for client in clients.values():
            client.kill()
            client.wait()
        subprocess.run([ENGINE, "rm", "-f", gsa.CONTAINER], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.rmtree(work, ignore_errors=True)
    return 1 if failed else 0


sys.exit(main())
