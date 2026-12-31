#!/usr/bin/python3
"""TEST ONLY (root, needs only Python and setpriv): goldfish-classroom-link
ends at once with all its connections when the teacher permission ends,
whatever it is doing. "ssh" is a stand-in that runs on. Not at the same time
as webfilter-test.py, whose guard stops such programs of its own on the whole
machine. Prints PASS or FAIL lines; exits 1 if a check failed."""

import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time

here = os.path.dirname(os.path.abspath(__file__))
HELPER = """
import importlib.machinery, importlib.util, os, sys, threading
sys.dont_write_bytecode = True
sys.path[:0] = [{here!r} + "/..", {here!r} + "/../../system/usr/lib/goldfish"]
loader = importlib.machinery.SourceFileLoader("link", {here!r} + "/../goldfish-classroom-link")
link = importlib.util.module_from_spec(importlib.util.spec_from_loader("link", loader))
loader.exec_module(link)
link.gc.identity = lambda: ("/key", None)
link.gc.show_socket = lambda _dir: {tmp!r} + "/show"
link.wol.Known = lambda: type("K", (), {{"listing": lambda _s: [], "update": lambda *_a: None}})()
os.environ.pop("PKEXEC_UID", None)
if sys.argv[1] == "locked":
    # The moment in question: the signal arrives while the main thread holds the lock.
    handle = link.handle_locked
    def slow(name, header, payload):
        if header["cmd"] == "wake":
            link.emit({{"type": "holding"}})
            threading.Event().wait()
        handle(name, header, payload)
    link.handle_locked = slow
link.main()
"""


def running(tmp):
    """The connections (stand-ins for ssh) still there."""
    return subprocess.run(["pgrep", "-f", f"^/bin/sh {tmp}/ssh"], capture_output=True, text=True).stdout.split()


def main():
    failed = 0
    for how, number in (("idle", signal.SIGTERM), ("locked", signal.SIGTERM), ("locked", signal.SIGKILL)):
        with tempfile.TemporaryDirectory() as tmp:
            with open(tmp + "/ssh", "w") as f:
                f.write("#!/bin/sh\ntrap '' TERM\necho '{\"type\":\"state\"}'\nwhile :; do sleep 0.1; done\n")
            os.chmod(tmp + "/ssh", 0o755)
            show = socket.socket(socket.AF_UNIX)
            show.bind(tmp + "/show")
            show.listen()
            process = subprocess.Popen([sys.executable, "-c", HELPER.format(here=here, tmp=tmp), how],
                                       env=dict(os.environ, PATH=tmp + ":" + os.environ["PATH"]),
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE)

            def send(**message):
                process.stdin.write(json.dumps(message).encode() + b"\n")
                process.stdin.flush()
            for name in ("r1-01", "r1-02"):
                send(cmd="connect", name=name, address="127.0.0.1", port=1)
                send(cmd="view", name=name, mode="watch", id=1)
                send(cmd="show", name=name)
            end = time.monotonic() + 10
            while len(running(tmp)) < 6 and time.monotonic() < end:
                time.sleep(0.05)
            before = len(running(tmp))
            if before != 6:     # why: what the helper said
                os.set_blocking(process.stdout.fileno(), False)
                print("   the helper:", process.stdout.read(4096), flush=True)
                os.set_blocking(process.stdout.fileno(), True)
            send(cmd="wake", name="r1-01") if how == "locked" else None
            while how == "locked" and b"holding" not in process.stdout.readline():
                pass
            process.send_signal(number)
            try:
                process.wait(1)
                ended = True
            except subprocess.TimeoutExpired:
                ended = False
            time.sleep(0.2)
            left = running(tmp)
            ok = before == 6 and ended and not left
            failed += not ok
            print(f"{'PASS' if ok else 'FAIL'}: {how}, {signal.Signals(number).name}: "
                  f"{'ended' if ended else 'hangs'}, {len(left)} of {before} connections left", flush=True)
            process.kill()
            process.wait()
            for pid in left:
                os.kill(int(pid), signal.SIGKILL)
            show.close()
    return 1 if failed else 0


sys.exit(main())
