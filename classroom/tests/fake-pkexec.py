#!/usr/bin/python3
"""TEST ONLY (container-test.sh, show-checks.sh): stands in for pkexec in the
test container, which has no polkitd, so that the app Klassenraum can run as
schule with its root helper as root, as on a teacher PC.

    fake-pkexec.py serve           as root: runs what a client asks for, as
                                   root, with PKEXEC_UID of the client
    fake-pkexec.py PROGRAM...      installed as "pkexec" in the PATH: the
                                   program's input and output are this one's
"""

import json
import os
import socket
import struct
import subprocess
import sys
import threading

PATH = "/run/fake-pkexec.sock"


def serve():
    try:
        os.unlink(PATH)
    except FileNotFoundError:
        pass
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(PATH)
    os.chmod(PATH, 0o666)
    server.listen(8)
    while True:
        conn, _ = server.accept()
        _pid, uid, _gid = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        line = b""
        while not line.endswith(b"\n"):
            line += conn.recv(1)
        process = subprocess.Popen(json.loads(line), stdin=conn, stdout=conn,
                                   env={**os.environ, "PKEXEC_UID": str(uid)})
        conn.close()
        threading.Thread(target=process.wait, daemon=True).start()


def client(argv):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.connect(PATH)
    sock.sendall(json.dumps(argv).encode() + b"\n")

    def up():
        while data := os.read(0, 65536):
            sock.sendall(data)
        sock.shutdown(socket.SHUT_WR)

    threading.Thread(target=up, daemon=True).start()
    while data := sock.recv(1 << 20):
        view = memoryview(data)
        while view:
            view = view[os.write(1, view):]
    return 0


if __name__ == "__main__":
    sys.exit(serve() if sys.argv[1:] == ["serve"] else client(sys.argv[1:]))
