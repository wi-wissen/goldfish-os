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
line = (f"\x15stty -echo -onlcr cols 400 2>/dev/null; echo {encoded} | base64 -d > /tmp/vmsh.{nonce}; "
        f"bash /tmp/vmsh.{nonce} 2>&1; echo __D\"\"ONE_{nonce} $?\n")
deadline = time.monotonic() + timeout
try:
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(timeout)
    s.connect(path)
    s.sendall(line.encode())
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
            text = buf[:m.start()].decode(errors="replace").replace("\r", "")
            # Drop the echoed command line, if the tty echoed it.
            text = "\n".join(l for l in text.split("\n") if encoded[:40] not in l)
            sys.stdout.write(text.lstrip("\n"))
            sys.exit(int(m.group(1)))
except OSError as e:
    print(f"vmsh: {e}", file=sys.stderr)
sys.exit(124)
