#!/usr/bin/python3
"""Probe of the sign-in at the school server, for the VM test
(server-accounts-test.sh). Runs as root on the device VM; passwords come on
stdin, never on a command line.

    server-session-probe.py helper
        each line of stdin is one request to the device's sign-in helper
        (/run/goldfish-server-session.sock, as Meine Dateien sends it);
        prints each answer as one JSON line
    server-session-probe.py api PATH
        one request straight to the paired school server with the device's
        token and the session the helper keeps (as a manipulated client
        could send it); stdin: the JSON body without the session (one line); prints
        {"status": HTTP status, "answer": ...}. A "session" in the body is
        sent as it is; "_token" in the body replaces the device's token (a
        device that is not paired)
"""

import json
import socket
import sys

sys.path.insert(0, "/usr/lib/goldfish")
import goldfish_server as gs  # noqa: E402


def helper():
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.connect("/run/goldfish-server-session.sock")
        stream = connection.makefile("rw", encoding="utf-8")
        for line in sys.stdin:
            if not line.strip().startswith("{"):
                continue   # e.g. the sudo password, when sudo did not ask
            stream.write(line.strip() + "\n")
            stream.flush()
            print(stream.readline().strip(), flush=True)


def api(path):
    with open(gs.PAIRING, encoding="utf-8") as f:
        pairing = json.load(f)
    with open(gs.PAIRED_CERT, encoding="ascii") as f:
        pem = f.read()
    try:
        with open("/run/goldfish/server-session.json", encoding="utf-8") as f:
            session = json.load(f)["session"]
    except (OSError, ValueError, KeyError):
        session = ""
    lines = [line for line in sys.stdin.read().splitlines() if line.strip().startswith("{")]
    body = json.loads(lines[-1] if lines else "{}")
    body.setdefault("session", session)
    token = body.pop("_token", pairing["token"])
    status, answer = gs.call(pairing["address"], pairing["fingerprint"], pem, "POST", path, body, token=token)
    print(json.dumps({"status": status, "answer": answer}))


if __name__ == "__main__":
    if sys.argv[1:] == ["helper"]:
        helper()
    elif len(sys.argv) == 3 and sys.argv[1] == "api":
        api(sys.argv[2])
    else:
        sys.exit(__doc__)
