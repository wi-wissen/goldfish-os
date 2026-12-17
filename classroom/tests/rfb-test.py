#!/usr/bin/python3
"""TEST ONLY (container-test.sh): checks of goldfish_rfb.py, the RFB server
and client of the large view, without a screen or a network. Prints PASS or
FAIL lines; exits 1 if a check failed.

    rfb-test.py [GROUP...]     groups: core interop (default: all)
"""

import os
import random
import struct
import sys

here = os.path.dirname(os.path.abspath(__file__))
for lib in ("/usr/lib/goldfish", os.path.join(here, "..")):
    if os.path.exists(os.path.join(lib, "goldfish_rfb.py")):
        sys.path.insert(0, lib)
        break
import goldfish_rfb as rfb  # noqa: E402

failed = []


def check(ok, text):
    print(("PASS: " if ok else "FAIL: ") + text, flush=True)
    if not ok:
        failed.append(text)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Pair:
    """A server and a client joined in memory."""

    def __init__(self, encodings=None, clock=None):
        self.to_client, self.to_server = [], []
        self.clock = clock or Clock()
        self.server = rfb.Server(self.to_client.append, name="test")
        self.client = rfb.Client(self.to_server.append, encodings=encodings)
        self.wire = 0
        self.flush()

    def flush(self):
        while self.to_client or self.to_server:
            while self.to_client:
                data = self.to_client.pop(0)
                self.wire += len(data)
                self.client.feed(data)
            while self.to_server:
                self.server.feed(self.to_server.pop(0))

    def frame(self, frame, w, h, seconds=1.0):
        self.clock.now += seconds
        self.server.set_frame(frame, w, h)
        self.server.pump()
        self.flush()


def picture(w, h, seed=1):
    """A made-up screen: flat areas, a few lines of 'text' (two colours and
    grey edges) and a noisy photo area."""
    rnd = random.Random(seed)
    px = bytearray(b"\xf0\xf0\xf0\x00" * (w * h))
    for y in range(h // 4, h // 2):
        for x in range(w // 8, w // 2):
            if (x // 3 + y // 5) % 4 == 0:
                px[(y * w + x) * 4:(y * w + x) * 4 + 4] = bytes((20, 20, 20, 0))
            elif (x + y) % 7 == 0:
                px[(y * w + x) * 4:(y * w + x) * 4 + 4] = bytes((128, 128, 128, 0))
    for y in range(h * 2 // 3, h):
        for x in range(w * 2 // 3, w):
            px[(y * w + x) * 4:(y * w + x) * 4 + 4] = bytes((rnd.randrange(256), rnd.randrange(256),
                                                              rnd.randrange(256), 0))
    return bytes(px)


def lossless_equal(a, b):
    return rfb.normalize(a) == rfb.normalize(b)


# --- Core: handshake, Raw, input ---------------------------------------------------

def core():
    w, h = 200, 130
    frame = picture(w, h)
    pair = Pair(encodings=(rfb.RAW,))
    pair.frame(frame, w, h)
    c = pair.client
    check((c.width, c.height, c.name) == (w, h, "test"), f"handshake 3.8, security None, ServerInit {w}x{h}")
    check(lossless_equal(bytes(c.framebuffer), frame), "Raw: the client's picture is the server's")
    before = pair.wire
    pair.frame(frame, w, h)
    check(pair.wire == before, "an unchanged picture sends nothing")
    changed = bytearray(frame)
    changed[(70 * w + 150) * 4:(70 * w + 150) * 4 + 3] = b"\x00\x00\xff"
    pair.frame(bytes(changed), w, h)
    check(lossless_equal(bytes(c.framebuffer), bytes(changed)), "a changed pixel: the picture again")

    keys, pointers = [], []
    pair.server.on_key = lambda *a: keys.append(a)
    pair.server.on_pointer = lambda *a: pointers.append(a)
    c.key(True, 0x61, 30)          # no QEMU key announced (Raw only): KeyEvent
    c.pointer(1, 10, 20)
    pair.flush()
    check(keys == [(True, 0x61, None)] and pointers == [(1, 10, 20)], f"KeyEvent and PointerEvent arrive: {keys} {pointers}")

    # Older versions and a foreign pixel format, by hand.
    for version, security in ((b"RFB 003.003\n", struct.pack(">I", 1)), (b"RFB 003.007\n", b"\x01\x01")):
        out = []
        s = rfb.Server(out.append)
        s.set_frame(frame, w, h)
        s.feed(version)
        if version.endswith(b"7\n"):
            s.feed(b"\x01")
        s.feed(b"\x01")
        data = b"".join(out)
        check(data.startswith(rfb.VERSION + security) and struct.unpack(">HH", data[len(rfb.VERSION + security):][:4]) == (w, h),
              f"version {version[4:11].decode()}: security and ServerInit")
    out = []
    s = rfb.Server(out.append)
    s.set_frame(frame, w, h)
    s.feed(rfb.VERSION + b"\x01\x01")
    s.feed(struct.pack(">B3x", 0) + struct.pack(">BBBBHHHBBB3x", 32, 24, 1, 1, 255, 255, 255, 0, 8, 16))
    s.feed(struct.pack(">BxHi", 2, 1, 0) + struct.pack(">BBHHHH", 3, 0, 0, 0, w, h))
    data = b"".join(out)
    pixel = data[-w * h * 4:][:4]
    check(pixel == bytes((0, 0xf0, 0xf0, 0xf0)), f"SetPixelFormat big endian, other shifts: Raw in that format ({pixel.hex()})")
    try:
        s.feed(b"\x07")
        check(False, "an unknown message is refused")
    except rfb.ProtocolError:
        check(True, "an unknown message is refused")
    try:
        rfb.Server(lambda d: None).feed(b"HTTP/1.1 200")
        check(False, "something that is not RFB is refused")
    except rfb.ProtocolError:
        check(True, "something that is not RFB is refused")
    check([rfb.evdev_to_xt(k) for k in (30, 86, 100, 106, 125, 99)] == [0x1e, 0x56, 0xb8, 0xcd, 0xdb, 0x54]
          and [rfb.xt_to_evdev(k) for k in (0x1e, 0x56, 0xb8, 0xcd, 0xdb, 0x54, 0xb7)] == [30, 86, 100, 106, 125, 99, 99],
          "XT and evdev keycodes (A, <>, AltGr, Right, Super, Print)")


# --- A foreign client: gvnccapture of gtk-vnc ----------------------------------------

def serve_once(listener, frame, w, h, log):
    """Serves one connection on LISTENER with the picture FRAME until it ends."""
    import select
    sock, _ = listener.accept()
    server = rfb.Server(sock.sendall, name="interop")
    server.set_frame(frame, w, h)
    try:
        while True:
            ready, _, _ = select.select([sock], [], [], 0.1)
            if ready:
                data = sock.recv(65536)
                if not data:
                    break
                server.feed(data)
            server.pump()
    except (OSError, rfb.ProtocolError) as error:
        log.append(str(error))
    log.append(f"encodings {sorted(server.encodings)} format {server.client_format} updates {server.updates}")
    sock.close()


def interop():
    import socket
    import subprocess
    import tempfile
    import threading
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    w, h = 320, 200
    frame = picture(w, h, seed=3)
    listener = socket.create_server(("127.0.0.1", 5977))
    log = []
    thread = threading.Thread(target=serve_once, args=(listener, frame, w, h, log), daemon=True)
    thread.start()
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "capture.png")
        result = subprocess.run(["gvnccapture", "127.0.0.1:77", out], capture_output=True, text=True, timeout=30)
        thread.join(5)
        listener.close()
        if not os.path.exists(out):
            check(False, f"gvnccapture: no picture ({result.stdout} {result.stderr} {log})")
            return
        p = GdkPixbuf.Pixbuf.new_from_file(out)
        n, stride = p.get_n_channels(), p.get_rowstride()
        pixels = p.get_pixels()
        got = bytearray(w * h * 4)
        for y in range(h):
            for x in range(w):
                r, g, b = pixels[y * stride + x * n:y * stride + x * n + 3]
                got[(y * w + x) * 4:(y * w + x) * 4 + 4] = bytes((b, g, r, 0))
    check((p.get_width(), p.get_height()) == (w, h) and lossless_equal(bytes(got), frame),
          f"gvnccapture (gtk-vnc) reads the picture: {p.get_width()}x{p.get_height()}, exact ({'; '.join(log)})")


def main(groups):
    groups = groups or ["core", "interop"]
    for group in groups:
        print(f"-- {group}", flush=True)
        globals()[group]()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
