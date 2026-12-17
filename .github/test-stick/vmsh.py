#!/usr/bin/env python3
"""SPIKE (claude/spike-tpm): run a command in the VM's debug shell on ttyS1.

    vmsh.py SOCKET TIMEOUT COMMAND

The command is sent base64-encoded to the root shell that
systemd.debug_shell=ttyS1 (and rd.systemd.debug_shell=ttyS1 in the initrd)
starts on the second serial port, which QEMU offers as a Unix socket. Prints
the command's output and exits with its exit status, or 124 on timeout.
"""
import base64
import re
import secrets
import socket
import sys
import time

path, timeout, command = sys.argv[1], float(sys.argv[2]), sys.argv[3]
nonce = secrets.token_hex(4)
encoded = base64.b64encode(command.encode()).decode()
# A tty line holds at most 4096 characters: send the script as a here
# document in short lines; mark where its output starts and ends.
chunks = [encoded[i:i + 200] for i in range(0, len(encoded), 200)]
line = (f"\x15stty -echo -onlcr cols 400 2>/dev/null; PS1=''; PS2=''\n"
        f"base64 -d > /tmp/vmsh.{nonce} <<'__B64__'\n" + "\n".join(chunks) + "\n__B64__\n"
        f"echo __S\"\"TART_{nonce}; bash /tmp/vmsh.{nonce} 2>&1; echo __D\"\"ONE_{nonce} $?\n")
deadline = time.monotonic() + timeout
try:
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(timeout)
    s.connect(path)
    for part in line.split("\n"):
        s.sendall((part + "\n").encode() if part else b"")
        time.sleep(0.02)
    buf = b""
    pattern = re.compile(rb"__DONE_" + nonce.encode() + rb" (\d+)")
    while time.monotonic() < deadline:
        s.settimeout(max(0.1, deadline - time.monotonic()))
        try:
            chunk = s.recv(65536)
        except socket.timeout:
            break
        if not chunk:
            break
        buf += chunk
        m = pattern.search(buf)
        if m:
            start = buf.rfind(b"__START_" + nonce.encode(), 0, m.start())
            body = buf[start + len(b"__START_") + len(nonce):m.start()] if start >= 0 else buf[:m.start()]
            text = body.decode(errors="replace").replace("\r", "")
            sys.stdout.write(text.lstrip("\n"))
            sys.exit(int(m.group(1)))
except OSError as e:
    print(f"vmsh: {e}", file=sys.stderr)
sys.exit(124)
