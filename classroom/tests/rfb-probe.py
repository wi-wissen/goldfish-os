#!/usr/bin/python3
"""TEST ONLY (container-test.sh): opens a large view of a device over SSH
with the school key, as goldfish-classroom-link does.

    rfb-probe.py client KEY NAME PORT MODE SECONDS OUT [ACTION...]
        the RFB client of goldfish_rfb.py; prints a JSON summary (size,
        bytes, updates, bytes per second) and saves the last picture as
        OUT.png. ACTION at a time in seconds after the first picture:
            T:type:TEXT       keys as keysyms (KeyEvent)
            T:keycode:EVDEV   one key by its evdev keycode (QEMU extended key)
            T:down:KEYSYM     a key pressed and not let go (hex keysym)
            T:click:X,Y       left click at X,Y of the picture
    rfb-probe.py bridge KEY NAME PORT MODE LISTEN SECONDS
        accepts one TCP connection on 127.0.0.1:LISTEN and passes it through
        a large view (for gvnccapture)
    rfb-probe.py command KEY NAME PORT COMMAND...
        runs an SSH command and prints what comes back (refused commands)
"""

import json
import os
import select
import socket
import subprocess
import sys
import tempfile
import threading
import time

here = os.path.dirname(os.path.abspath(__file__))
for lib in ("/usr/lib/goldfish", os.path.join(here, "..")):
    if os.path.exists(os.path.join(lib, "goldfish_rfb.py")):
        sys.path.insert(0, lib)
        break
import goldfish_rfb as rfb  # noqa: E402


def ssh(key, name, port, command):
    public = subprocess.run(["ssh-keygen", "-y", "-f", key], capture_output=True, text=True,
                            check=True).stdout.strip()
    known = tempfile.NamedTemporaryFile("w", suffix=".known_hosts", delete=False)
    known.write(f"@cert-authority * {public}\n")
    known.close()
    return subprocess.Popen(
        ["ssh", "-F", "none", "-T", "-x", "-a", "-i", key, "-o", "IdentitiesOnly=yes",
         "-o", "IdentityAgent=none", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
         "-o", f"UserKnownHostsFile={known.name}", "-o", "GlobalKnownHostsFile=/dev/null",
         "-o", f"HostKeyAlias={name}", "-o", "CheckHostIP=no", "-o", "LogLevel=ERROR",
         "-p", port, "-l", "goldfish-classroom", "127.0.0.1", *command],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def jpeg_decode(data):
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    loader = GdkPixbuf.PixbufLoader.new_with_type("jpeg")
    loader.write(data)
    loader.close()
    p = loader.get_pixbuf()
    w, h, stride = p.get_width(), p.get_height(), p.get_rowstride()
    pixels = p.get_pixels()
    return b"".join(pixels[r * stride:r * stride + w * 3] for r in range(h)), w, h


def save_png(framebuffer, width, height, path):
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
    rgb = bytes(rfb.bgrx_to_rgb(bytes(framebuffer)))
    GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(rgb), GdkPixbuf.Colorspace.RGB, False, 8,
                                    width, height, width * 3).savev(path, "png", [], [])


def client(key, name, port, mode, seconds, out, actions):
    process = ssh(key, name, port, ["view", mode])
    lock = threading.Lock()
    first = threading.Event()
    seconds_bytes = []
    start = time.monotonic()

    def write(data):
        with lock:
            try:
                process.stdin.write(data)
                process.stdin.flush()
            except OSError:
                pass

    c = rfb.Client(write, jpeg_decode, on_update=first.set)
    errors = []

    def read():
        while True:
            data = process.stdout.read1(1 << 20)
            if not data:
                break
            second = int(time.monotonic() - start)
            while len(seconds_bytes) <= second:
                seconds_bytes.append(0)
            seconds_bytes[second] += len(data)
            try:
                c.feed(data)
            except rfb.ProtocolError as error:
                errors.append(str(error))
                break

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    first.wait(15)
    t0 = time.monotonic()
    first_at = round(t0 - start, 2)
    for action in sorted(actions, key=lambda a: float(a.split(":", 1)[0])):
        at, kind, arg = action.split(":", 2)
        time.sleep(max(0.0, t0 + float(at) - time.monotonic()))
        if kind == "type":
            for ch in arg:
                c.key(True, ord(ch))
                c.key(False, ord(ch))
                time.sleep(0.05)
        elif kind == "down":
            c.key(True, int(arg, 16))
        elif kind == "keycode":
            c.key(True, 0, int(arg))
            c.key(False, 0, int(arg))
        elif kind == "click":
            x, y = (int(v) for v in arg.split(","))
            c.pointer(0, x, y)
            time.sleep(0.1)
            c.pointer(1, x, y)
            time.sleep(0.05)
            c.pointer(0, x, y)
    time.sleep(max(0.0, t0 + seconds - time.monotonic()))
    received = c.bytes_received
    try:
        process.stdin.close()
    except OSError:
        pass
    process.terminate()
    process.wait(5)
    if c.width:
        save_png(c.framebuffer, c.width, c.height, out + ".png")
    print(json.dumps({"summary": {
        "width": c.width, "height": c.height, "updates": c.updates, "bytes": received,
        "first_picture": first_at, "keycodes": c.keycodes, "per_second": seconds_bytes,
        "errors": errors, "stderr": process.stderr.read().decode(errors="replace").strip()[-300:]}}), flush=True)


def bridge(key, name, port, mode, listen, seconds):
    server = socket.create_server(("127.0.0.1", int(listen)))
    server.settimeout(seconds)
    try:
        sock, _ = server.accept()
    except TimeoutError:
        print("bridge: nobody came")
        return
    process = ssh(key, name, port, ["view", mode])
    out = process.stdout.fileno()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        ready, _, _ = select.select([sock, out], [], [], 0.5)
        if sock in ready:
            data = sock.recv(65536)
            if not data:
                break
            process.stdin.write(data)
            process.stdin.flush()
        if out in ready:
            data = os.read(out, 1 << 20)
            if not data:
                break
            sock.sendall(data)
    sock.close()
    process.terminate()
    process.wait(5)


def command(key, name, port, words):
    process = ssh(key, name, port, words)
    try:
        stdout, stderr = process.communicate(b"", timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
        stdout, stderr = process.communicate()
    print(json.dumps({"exit": process.returncode, "stdout": stdout[:200].decode(errors="replace"),
                      "stderr": stderr.decode(errors="replace").strip()[-300:]}))


def main(args):
    if args[:1] == ["client"] and len(args) >= 7:
        client(*args[1:5], float(args[5]), args[6], args[7:])
    elif args[:1] == ["bridge"] and len(args) == 7:
        bridge(*args[1:6], float(args[6]))
    elif args[:1] == ["command"] and len(args) >= 5:
        command(*args[1:4], args[4:])
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
