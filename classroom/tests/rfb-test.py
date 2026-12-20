#!/usr/bin/python3
"""TEST ONLY (container-test.sh): checks of goldfish_rfb.py, the RFB server
and client of the large view, without a screen or a network. Prints PASS or
FAIL lines; exits 1 if a check failed.

    rfb-test.py [GROUP...]     groups: core tight budget show interop (default: all)
"""

import os
import random
import struct
import sys
import time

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


def jpeg_encode(rgb, w, h, quality):
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
    pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(rgb), GdkPixbuf.Colorspace.RGB, False, 8, w, h, w * 3)
    return pixbuf.save_to_bufferv("jpeg", ["quality"], [str(quality)])[1]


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


class Pair:
    """A server and a client joined in memory."""

    def __init__(self, encodings=None, clock=None, budget=None):
        self.to_client, self.to_server = [], []
        self.clock = clock or Clock()
        self.server = rfb.Server(self.to_client.append, name="test", jpeg=jpeg_encode,
                                 budget=budget, clock=self.clock)
        self.client = rfb.Client(self.to_server.append, jpeg_decode, encodings=encodings)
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


def mean_error(a, b):
    a, b = rfb.normalize(a), rfb.normalize(b)
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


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
    check(lossless_equal(bytes(c.framebuffer), bytes(changed)) and pair.wire - before < 64 * 64 * 4 + 100,
          f"one changed pixel: one tile, {pair.wire - before} bytes")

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


# --- Tight: changed tiles, lossless text, JPEG for photos ------------------------------

TEXT = "Heute haben wir im Unterricht ueber Fotosynthese gesprochen. Die Pflanze nimmt Licht auf. " * 4
W, H = 1280, 800


def scene(kind, n, fps=5):
    """N frames (BGRx, W x H) of a scene: still, typing (7 characters a
    second), video (a moving picture of 640x360) or noise (random pixels in
    640x360)."""
    import cairo
    rnd = random.Random(7)
    for i in range(n):
        surface = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
        cr = cairo.Context(surface)
        cr.set_source_rgb(1, 1, 1)
        cr.paint()
        cr.set_source_rgb(0.1, 0.1, 0.12)
        cr.select_font_face("Sans")
        cr.set_font_size(16)
        typed = TEXT[:int(i * 7 / fps)] if kind == "typing" else TEXT[:120]
        for line in range(0, len(typed), 100):
            cr.move_to(40, 60 + line // 100 * 24)
            cr.show_text(typed[line:line + 100])
        if kind == "video":
            t = i / fps
            gradient = cairo.LinearGradient(320 + 200 * t, 200, 960, 560 - 100 * t)
            gradient.add_color_stop_rgb(0, 0.2, 0.5 + 0.2 * (i % 3), 0.9)
            gradient.add_color_stop_rgb(1, 0.9, 0.4, 0.1)
            cr.set_source(gradient)
            cr.rectangle(320, 200, 640, 360)
            cr.fill()
            for k in range(12):
                cr.set_source_rgb(rnd.random(), rnd.random(), rnd.random())
                cr.arc(320 + (k * 53 + i * 17) % 640, 200 + (k * 31 + i * 11) % 360, 20 + k * 2, 0, 6.3)
                cr.fill()
        surface.flush()
        data = bytes(surface.get_data())
        if kind == "noise":
            rows = bytearray(data)
            for y in range(200, 560):
                rows[(y * W + 320) * 4:(y * W + 960) * 4] = os.urandom(640 * 4)
            data = bytes(rows)
        yield data


def run_scene(kind, seconds, budget=None, fps=5):
    """Bytes a minute and CPU seconds a second for a scene, after the first
    complete picture; BUDGET makes the server's Budget (default: none)."""
    clock = Clock()
    pair = Pair(clock=clock, budget=budget(clock=clock) if budget else rfb.Budget(rate=10 ** 9, clock=clock))
    frames = scene(kind, int(seconds * fps) + 1, fps)
    pair.frame(next(frames), W, H)
    start = pair.wire
    cpu = time.process_time()
    rates = []
    for frame in frames:
        pair.frame(frame, W, H, 1 / fps)
        rates.append(pair.server.budget.bytes_in_window() / pair.server.budget.window)
    cpu = (time.process_time() - cpu) / seconds
    return pair, (pair.wire - start) * 60 / seconds, cpu, rates


def tight():
    pair, per_minute, _cpu, _r = run_scene("still", 4)
    check(per_minute == 0, "still screen: nothing after the first picture")
    pair, per_minute, cpu, _r = run_scene("typing", 10)
    last = list(scene("typing", 51))[-1]
    check(lossless_equal(bytes(pair.client.framebuffer), last) and per_minute < 400 * 1024,
          f"typing, 7 characters a second: lossless, {per_minute / 1024:.0f} KB/min (limit 400), "
          f"server and client CPU {cpu * 100:.0f} % (plan: 490 KB/min with 64x64 tiles)")
    pair, per_minute, cpu, _r = run_scene("video", 10)
    last = list(scene("video", 51))[-1]
    fb = rfb.normalize(bytes(pair.client.framebuffer))
    text_exact = all(fb[y * W * 4:(y * W + W) * 4] == rfb.normalize(last[y * W * 4:(y * W + W) * 4])
                     for y in range(0, 150))
    check(text_exact and mean_error(bytes(pair.client.framebuffer), last) < 4 and per_minute < 15 * 1024 * 1024,
          f"video 640x360 at 5 frames a second, no budget: text lossless, the video JPEG, "
          f"{per_minute / 1024 / 1024:.1f} MB/min (limit 15; plan: 13), server and client CPU {cpu * 100:.0f} %")
    # Tight's pieces: Fill, palette, copy filter, JPEG, small data without zlib.
    pair = Pair(clock=Clock())
    w, h = 130, 70
    frame = picture(w, h)
    pair.frame(frame, w, h)
    fb = rfb.normalize(bytes(pair.client.framebuffer))
    check(all(fb[y * w * 4:(y * w + 64) * 4] == rfb.normalize(frame[y * w * 4:(y * w + 64) * 4]) for y in range(h))
          and mean_error(fb, frame) < 8, "Tight with a picture whose size is no multiple of 64")
    rects = list(rfb.merge({(0, 0): "lossless", (1, 0): "lossless", (2, 0): "photo", (0, 1): "lossless",
                            (1, 1): "lossless", (2, 1): "photo", (1, 2): "lossless"}, 32))
    check(sorted(rects) == [(0, 0, 2, 2, "lossless"), (1, 2, 2, 3, "lossless"), (2, 0, 3, 2, "photo")],
          f"tiles merged into rectangles: {sorted(rects)}")
    check(rfb.compact_length(10000) == b"\x90\x4e" and rfb.compact_length(127) == b"\x7f"
          and rfb.compact_length(20000) == b"\xa0\x9c\x01", "Tight's compact length (rfbproto example 10000 = 90 4E)")


# --- The budget: 1 Mbit/s per large view -----------------------------------------------

def budget():
    clock = Clock()
    b = rfb.Budget(clock=clock)
    check((b.fps, b.quality, b.divisor) == (5, 70, 1), "stage L0: 5 frames a second, JPEG quality 70, full resolution")
    b.record(300_000)
    check(b.stage == 1 and not b.may_send(), "over the budget: one stage down, and nothing more until the window is below it")
    clock.now += 0.5
    b.record(300_000)
    check(b.stage == 1, "at most one stage down a second")
    clock.now += 2.5
    b.update()
    clock.now += 4.9
    b.update()
    check(b.stage == 1, "under half of the budget for less than 5 s: no stage up")
    clock.now += 0.2
    b.update()
    check(b.stage == 0 and b.may_send(), "under half of the budget for 5 s: one stage up")

    # Noise (the worst case): 30 s of random pixels in 640x360 at 5 frames a second.
    clock = Clock()
    pair = Pair(clock=clock)
    frames = scene("noise", 151)
    pair.frame(next(frames), W, H)
    start_bytes, start = pair.wire, clock.now
    windows = []
    for frame in frames:
        pair.frame(frame, W, H, 0.2)
        windows.append(pair.server.budget.bytes_in_window())
    rate = (pair.wire - start_bytes) / (clock.now - start)
    stage = pair.server.budget.stage
    check(rate <= 125_000 and max(windows) <= 2 * 125_000 and stage >= 2,
          f"noise for 30 s: {rate * 8 / 1000:.0f} kbit/s on average (budget 1000), largest 2-s window "
          f"{max(windows) * 4 / 1000:.0f} kbit/s, stage L{stage}, picture {pair.client.width}x{pair.client.height}")
    video, per_minute, _cpu, _r = run_scene("video", 20, budget=rfb.Budget)
    check(per_minute / 60 <= 125_000, f"video 640x360 with the budget: {per_minute / 60 * 8 / 1000:.0f} kbit/s, "
          f"stage L{video.server.budget.stage}, {video.server.updates} updates in 20 s")
    # A long video that changes much of the screen (as a YouTube video in
    # the large view; the noise scene, which drives the budget to half
    # resolution): the client never
    # shows a black picture, even when the resolution changes; no second
    # carries much more than the budget; the resolution does not swing.
    clock = Clock()
    pair = Pair(clock=clock, budget=rfb.Budget(clock=clock))
    black, sizes, per_second = [], [], {}

    def on_update(c=pair.client):
        fb = c.framebuffer
        black.append(fb.count(0) > len(fb) * 0.6)   # BGRx: black pixels are mostly zero bytes
        if not sizes or sizes[-1] != (c.width, c.height):
            sizes.append((c.width, c.height))
    pair.client.on_update = on_update
    frames = scene("noise", 301)
    pair.frame(next(frames), W, H)
    last_wire = pair.wire
    for frame in frames:
        pair.frame(frame, W, H, 0.2)
        second = int(clock.now)
        per_second[second] = per_second.get(second, 0) + pair.wire - last_wire
        last_wire = pair.wire
    peak = max(list(per_second.values())[1:])
    check(not any(black) and len(sizes) <= 3 and peak <= 1.3 * 125_000,
          f"changing picture for 60 s with the budget: {sum(black)} black pictures shown of {len(black)} "
          f"(resolution changes shown: {sizes}), largest second {peak * 8 / 1000:.0f} kbit/s (budget 1000)")
    # Quiet, then typing: back to full resolution and lossless.
    for frame in scene("still", 1):
        for _ in range(150):
            pair.frame(frame, W, H, 0.2)
    stage = pair.server.budget.stage
    typing = list(scene("typing", 6))
    for frame in typing:
        pair.frame(frame, W, H, 0.2)
    check(stage == 0 and (pair.client.width, pair.client.height) == (W, H)
          and lossless_equal(bytes(pair.client.framebuffer), typing[-1]),
          f"after 30 s of quiet: stage L{stage}, then typing at {pair.client.width}x{pair.client.height}, lossless")


# --- A foreign client: gvnccapture of gtk-vnc ----------------------------------------

def serve_once(listener, frame, w, h, log):
    """Serves one connection on LISTENER with the picture FRAME until it ends."""
    import select
    sock, _ = listener.accept()
    server = rfb.Server(sock.sendall, name="interop", jpeg=jpeg_encode)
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
    # The photo corner may be JPEG; the rest must be exact.
    exact = all(got[(y * w) * 4:(y * w + w * 2 // 3) * 4] == frame[(y * w) * 4:(y * w + w * 2 // 3) * 4]
                for y in range(h))
    check((p.get_width(), p.get_height()) == (w, h) and exact and mean_error(bytes(got), frame) < 8,
          f"gvnccapture (gtk-vnc) reads the picture: {p.get_width()}x{p.get_height()}, text and flat areas exact, "
          f"mean error {mean_error(bytes(got), frame):.2f} ({'; '.join(log)})")


def show():
    """Bildschirm zeigen: one encoding for all viewers (goldfish_classroom_show.py)."""
    import goldfish_classroom_show as show_module
    clock = Clock()
    broadcast = show_module.Broadcast(jpeg_encode, clock=clock)
    wires = []

    def join():
        to_client, to_server = [], []
        viewer = show_module.Viewer(to_client.append, "test")
        client = rfb.Client(to_server.append, jpeg_decode)
        broadcast.add(viewer)
        wires.append((viewer, client, to_client, to_server, []))
        return client

    def flush(skip=()):
        """Carries the bytes; a viewer in SKIP takes nothing (a slow connection)."""
        for _ in range(12):     # the handshake takes several turns
            for viewer, client, to_client, to_server, got in wires:
                if viewer in skip:
                    continue
                while to_client:
                    data = to_client.pop(0)
                    got.append(data)
                    client.feed(data)
                viewer.idle = True
                while to_server:
                    viewer.feed(to_server.pop(0))
            broadcast.pump()

    def step(frame, seconds=1.0, skip=()):
        clock.now += seconds
        broadcast.set_frame(frame, w, h)
        broadcast.pump()
        flush(skip)

    w, h = 200, 130
    first = picture(w, h)
    a, b = join(), join()
    step(first)
    error = mean_error(bytes(a.framebuffer), first)
    check(a.complete and b.complete and error < 12 and bytes(a.framebuffer) == bytes(b.framebuffer),
          f"two viewers get the first picture, the same one (mean error {error:.1f}, complete {a.complete})")
    encoded = broadcast.updates
    second = bytearray(first)
    second[0:4 * 30] = bytes((1, 2, 3, 0)) * 30
    second = bytes(second)
    step(second)
    check(broadcast.updates == encoded + 1 and wires[0][4][-1] == wires[1][4][-1],
          "a change is encoded once and both viewers get the same bytes")
    check(lossless_equal(bytes(a.framebuffer)[:4 * 30], second[:4 * 30]), "the changed text is lossless")
    sent = broadcast.bytes_sent
    step(second)
    step(second)
    check(broadcast.bytes_sent == sent, "a still screen sends nothing")
    # A viewer that joins later decodes the updates on its own (zlib reset).
    c = join()
    step(second)
    third = bytearray(second)
    third[4 * w * 70:4 * w * 70 + 4 * 50] = bytes((9, 9, 200, 0)) * 50
    third = bytes(third)
    step(third)
    error = mean_error(bytes(c.framebuffer), third)
    check(c.complete and bytes(c.framebuffer) == bytes(a.framebuffer) and error < 12,
          f"a viewer that joins later gets the whole picture and reads the next update (mean error {error:.1f})")
    # A slow viewer misses updates and gets its tiles from the newest picture.
    slow = wires[1][0]
    fourth = bytearray(third)
    fourth[4 * w * 100:4 * w * 100 + 4 * 40] = bytes((200, 9, 9, 0)) * 40
    fourth = bytes(fourth)
    step(fourth, skip=(slow,))
    fifth = bytearray(fourth)
    fifth[0:4 * 30] = bytes((7, 7, 7, 0)) * 30
    fifth = bytes(fifth)
    step(fifth, skip=(slow,))
    check(bytes(b.framebuffer) != bytes(a.framebuffer) and mean_error(bytes(a.framebuffer), fifth) < 12,
          "a slow viewer holds nobody up")
    step(fifth)
    step(fifth)
    check(bytes(b.framebuffer) == bytes(a.framebuffer), "the slow viewer catches up with the newest picture")
    # The rate: at most UPDATES_PER_SECOND, and a large update makes the next one wait.
    before = broadcast.updates
    for i in range(20):
        frame = bytearray(fifth)
        frame[0:4] = bytes((i, i, i, 0))
        step(bytes(frame), seconds=0.05)
    check(broadcast.updates - before <= show_module.UPDATES_PER_SECOND + 1,
          f"20 changes in a second: {broadcast.updates - before} updates (at most {show_module.UPDATES_PER_SECOND} a second)")
    rnd = random.Random(5)
    big_w, big_h = 640, 480
    w, h = big_w, big_h
    noise = bytes(rnd.randrange(256) if i % 4 != 3 else 0 for i in range(big_w * big_h * 4))
    step(noise, seconds=5)
    size = len(wires[0][4][-1])
    wait = broadcast.next_time - clock.now
    check(a.width == big_w and bytes(a.framebuffer) == bytes(c.framebuffer),
          "a new screen size reaches the viewers (DesktopSize), then the picture")
    check(abs(wait - max(1 / show_module.UPDATES_PER_SECOND, size / show_module.BYTES_PER_SECOND)) < 0.01,
          f"after an update of {size} bytes the next one waits {wait:.2f} s ({show_module.BYTES_PER_SECOND} bytes a second for each viewer)")
    # Input of a viewer goes nowhere.
    a.key(True, 0x61)
    a.pointer(1, 5, 5)
    flush()
    check(wires[0][0].on_key is None and wires[0][0].on_pointer is None, "keys and pointer of a viewer are dropped")


def main(groups):
    groups = groups or ["core", "tight", "budget", "show", "interop"]
    for group in groups:
        print(f"-- {group}", flush=True)
        globals()[group]()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
