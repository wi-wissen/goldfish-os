"""RFB 3.8 (the VNC protocol) for the large view of the classroom management.

The pupil side (goldfish-classroom-capture) is the server, the app
Klassenraum the client. Both ends only ever run on Goldfish OS, behind the
SSH channel that authenticated the controlling device, so this is a small
part of the protocol (the community specification, rfbproto.rst):

    versions 3.3, 3.7, 3.8; security type None (the channel is already
    authenticated and encrypted); one pixel format for the server's pictures
    (32 bits, depth 24, little endian, red shift 16 = Mutter's BGRx); a
    client may ask for another true-colour format with 8 bits per colour.
    Encodings: Raw (0), Tight (7) with Fill, JPEG and zlib with the copy or
    palette filter; pseudo-encodings DesktopSize (-223), JPEG quality level
    (-32..-23) and QEMU Extended Key Event (-258).
    Client messages: SetPixelFormat, SetEncodings, FramebufferUpdateRequest,
    KeyEvent, PointerEvent, ClientCutText (read and dropped), QEMU Extended
    Key Event.

No clipboard, no cursor pseudo-encoding (the pointer is part of the picture),
one monitor. The classes here do no input or output of their own: the caller
feeds received bytes and passes a function that writes, so that they can be
tested without a network or a screen.

The server sends only the 64x64 tiles that changed since the client's last
picture, and keeps to a budget: about 1 Mbit/s per large view (Budget).
"""

import collections
import struct
import time
import zlib

VERSION = b"RFB 003.008\n"
RAW, TIGHT = 0, 7
DESKTOP_SIZE, QEMU_KEY = -223, -258
QUALITY_LEVELS = range(-32, -22)     # JPEG quality level 0..9
TILE = 64
MAX_TIGHT_WIDTH = 2048
MAX_CUT_TEXT = 1 << 20
# The largest screen the client takes: 8K with room for the Dock beside it.
MAX_SIDE, MAX_PIXELS = 16384, 8192 * 4608
PALETTE_MAX = 256
# The server's pixel format: BGRx in memory.
PIXEL_FORMAT = struct.pack(">BBBBHHHBBB3x", 32, 24, 0, 1, 255, 255, 255, 16, 8, 0)


class ProtocolError(Exception):
    pass


# --- Keys: QEMU's XT keycodes and Linux evdev keycodes ---------------------------------

# XT scancode set 1, single byte: the same number as the evdev keycode, except
# 0x54 (SysRq). Two bytes 0xe0 xx: xx | 0x80 (rfbproto, QEMU Extended Key Event).
_XT_EXTENDED = {0x9c: 96, 0x9d: 97, 0xb5: 98, 0xb7: 99, 0xb8: 100, 0xc6: 119, 0xc7: 102, 0xc8: 103,
                0xc9: 104, 0xcb: 105, 0xcd: 106, 0xcf: 107, 0xd0: 108, 0xd1: 109, 0xd2: 110, 0xd3: 111,
                0xdb: 125, 0xdc: 126, 0xdd: 127}
_EVDEV_EXTENDED = {evdev: xt for xt, evdev in _XT_EXTENDED.items()}


def xt_to_evdev(xt):
    """The evdev keycode of an XT keycode, or None."""
    if xt == 0x54:
        return 99
    if 0 < xt < 0x59:
        return xt
    return _XT_EXTENDED.get(xt)


def evdev_to_xt(evdev):
    """The XT keycode of an evdev keycode, or None."""
    if evdev == 99:
        return 0x54
    if 0 < evdev < 0x59 and evdev != 84:
        return evdev
    return _EVDEV_EXTENDED.get(evdev)


# --- Small helpers ---------------------------------------------------------------------

def compact_length(n):
    """Tight's length in one to three bytes."""
    if n < 0x80:
        return bytes([n])
    if n < 0x4000:
        return bytes([n & 0x7f | 0x80, n >> 7])
    return bytes([n & 0x7f | 0x80, (n >> 7) & 0x7f | 0x80, n >> 14])


def bgrx_to_rgb(data):
    """BGRx pixels as Tight's TPIXEL (R, G, B)."""
    n = len(data) // 4
    out = bytearray(n * 3)
    out[0::3] = data[2::4]
    out[1::3] = data[1::4]
    out[2::3] = data[0::4]
    return out


def rgb_to_bgrx(data):
    n = len(data) // 3
    out = bytearray(n * 4)
    out[0::4] = data[2::3]
    out[1::4] = data[1::3]
    out[2::4] = data[0::3]
    out[3::4] = b"\xff" * n
    return out


def jpeg_size(data):
    """(width, height) in the header of a JPEG with 8 bits per colour; None if
    DATA is anything else. The client looks at this before a decoder gets the
    data of another device."""
    if data[:3] != b"\xff\xd8\xff":
        return None
    at = 2
    while at + 4 <= len(data) and data[at] == 0xff:
        marker = data[at + 1]
        if marker == 0xff:              # fill byte
            at += 1
            continue
        if marker in (0xc0, 0xc1, 0xc2):    # start of frame: baseline, extended, progressive
            head = data[at + 4:at + 9]
            if len(head) < 5 or head[0] != 8:
                return None
            height, width = struct.unpack(">HH", head[1:])
            return width, height
        if not (0xe0 <= marker <= 0xef or marker in (0xc4, 0xdb, 0xdd, 0xfe)):
            return None                 # only application data, tables and comments come before it
        at += 2 + struct.unpack(">H", data[at + 2:at + 4])[0]
    return None


_zeros = {}


def normalize(frame):
    """A BGRx picture with the unused fourth byte 0, so that equal colours are
    equal numbers."""
    n = len(frame) // 4
    zeros = _zeros.get(n)
    if zeros is None:
        _zeros.clear()
        zeros = _zeros[n] = bytes(n)
    out = bytearray(frame)
    out[3::4] = zeros
    return bytes(out)


def downscale(frame, width, height):
    """Every second pixel of every second row."""
    pixels = memoryview(frame).cast("I")
    rows = [pixels[y * width:(y + 1) * width:2].tobytes() for y in range(0, height - 1, 2)]
    return b"".join(rows), (width + 1) // 2, height // 2


def crop(frame, stride, x, y, w, h):
    """The pixels of a rectangle, row after row."""
    return b"".join(frame[(y + row) * stride + x * 4:(y + row) * stride + (x + w) * 4] for row in range(h))


def changed_tiles(frame, previous, width, height):
    """(tx, ty) of the 64x64 tiles that differ; all of them without a previous picture."""
    stride = width * 4
    columns = range((width + TILE - 1) // TILE)
    tiles = []
    for ty in range((height + TILE - 1) // TILE):
        y0, y1 = ty * TILE, min(height, ty * TILE + TILE)
        if previous is not None and frame[y0 * stride:y1 * stride] == previous[y0 * stride:y1 * stride]:
            continue
        for tx in columns:
            a, b = tx * TILE * 4, min(width, tx * TILE + TILE) * 4
            if previous is None or any(frame[r * stride + a:r * stride + b] != previous[r * stride + a:r * stride + b]
                                       for r in range(y0, y1)):
                tiles.append((tx, ty))
    return tiles


# --- The budget --------------------------------------------------------------------

# Stages: frames per second, JPEG quality, divisor of the resolution.
STAGES = ((5, 70, 1), (3, 50, 1), (2, 40, 1), (1, 40, 2))
# Back from half to full resolution only when the picture is nearly still:
# full resolution costs four times the pixels and twice the frames, and
# every change of the resolution sends a complete picture. Without this a
# video swings between the two every few seconds (each swing a complete
# picture above the budget).
UP_FROM_HALF_FACTOR = 8
UP_FROM_HALF_SECONDS = 10


class Budget:
    """At most RATE bytes a second, measured over WINDOW seconds.

    The window is an average; besides, no second carries more than RATE
    (a single update larger than that waits until the second is empty).
    Over the budget, or held back by it: one stage down (fewer frames, lower JPEG quality, at the
    last stage half the resolution), at most once a second. Under half of
    the budget for 5 seconds: one stage up (from half resolution: under an
    eighth for 10 seconds). Nothing is sent while the window
    has no room for another update a quarter larger than the last one (the brake
    that holds even when a picture compresses badly). Lossless tiles stay lossless at every stage.
    """

    def __init__(self, rate=125_000, window=2.0, clock=time.monotonic):
        self.rate, self.window, self.clock = rate, window, clock
        self.second = min(1.0, window)    # and no more than RATE in any second
        self.stage = 0
        self.sent = collections.deque()   # (time, bytes, counts for the stage)
        self.last_send = -1e9
        self.last_size = 0
        self.last_change = -1e9
        self.low_since = None

    def _purge(self, now):
        while self.sent and self.sent[0][0] <= now - self.window:
            self.sent.popleft()

    def bytes_in_window(self, staged_only=False):
        self._purge(self.clock())
        return sum(n for _t, n, staged in self.sent if staged or not staged_only)

    def bytes_in_second(self):
        now = self.clock()
        return sum(n for t, n, _staged in self.sent if t > now - self.second)

    @property
    def fps(self):
        return STAGES[self.stage][0]

    @property
    def quality(self):
        return STAGES[self.stage][1]

    @property
    def divisor(self):
        return STAGES[self.stage][2]

    def may_send(self):
        """True if the stage's frame rate allows the next update and the
        window has room for one of the size of the last."""
        now = self.clock()
        if now - self.last_send < 1 / self.fps - 0.005:
            return False
        limit = self.rate * self.window
        per_second = self.rate * self.second
        if self.bytes_in_window() + min(self.last_size * 1.25, limit) <= limit and \
                self.bytes_in_second() + min(self.last_size * 1.25, per_second) <= per_second:
            return True
        self.down(now)
        return False

    def down(self, now):
        self.low_since = None
        if self.stage < len(STAGES) - 1 and now - self.last_change >= 1:
            self.stage += 1
            self.last_change = now

    def record(self, n, staged=True):
        """N bytes were sent; STAGED False for a complete picture the client
        asked for (it does not count for the stage)."""
        now = self.clock()
        self.last_size = n
        self.sent.append((now, n, staged))
        self.last_send = now
        self.update()

    def update(self):
        now = self.clock()
        rate = self.bytes_in_window(staged_only=True) / self.window
        if rate > self.rate:
            self.down(now)
        elif rate < self.rate / (UP_FROM_HALF_FACTOR if self.divisor > 1 else 2):
            if self.low_since is None:
                self.low_since = now
            elif self.stage > 0 and now - self.low_since >= (UP_FROM_HALF_SECONDS if self.divisor > 1 else 5):
                self.stage -= 1
                self.last_change = self.low_since = now
        else:
            self.low_since = None


# --- Parsing -----------------------------------------------------------------------

class _Parser:
    """Runs the generator self._protocol(): it yields how many bytes it needs
    next and gets them."""

    def __init__(self):
        self._buffer = bytearray()
        self._gen = self._protocol()
        self._need = next(self._gen)

    def feed(self, data):
        self._buffer += data
        while self._need is not None and len(self._buffer) >= self._need:
            chunk = bytes(self._buffer[:self._need])
            del self._buffer[:self._need]
            try:
                self._need = self._gen.send(chunk)
            except StopIteration:
                self._need = None

    def _protocol(self):
        raise NotImplementedError
        yield 0


def _version(data):
    if data[:4] != b"RFB " or data[7:8] != b"." or data[11:12] != b"\n" or not data[4:11].replace(b".", b"").isdigit():
        raise ProtocolError(f"not RFB: {data!r}")
    return int(data[4:7]), int(data[8:11])


# --- Server ------------------------------------------------------------------------

class Server(_Parser):
    """The pupil side of one large view.

    write(bytes) sends; on_key(down, keysym, xt_keycode_or_None) and
    on_pointer(button_mask, x, y) get the input (coordinates in the full
    picture). jpeg(rgb_bytes, width, height, quality) returns a JFIF picture.
    Call set_frame() with every new picture and pump() whenever the output is
    written and on a timer: it sends an update if the client asked for one,
    something changed and the budget allows it.
    """

    def __init__(self, write, name="Goldfish", jpeg=None, budget=None, clock=time.monotonic):
        self.write, self.name, self.jpeg = write, name, jpeg
        self.clock = clock
        self.budget = budget or Budget(clock=clock)
        self.on_key = self.on_pointer = None
        self.encodings = set()
        self.quality_level = None
        self.client_format = None       # None: the server's own
        self.initialised = False        # ServerInit sent
        self.wants_init = False
        self.request = None             # (incremental) of the pending update request
        self.frame = None               # (normalized BGRx, width, height), full resolution
        self.frame_serial = 0
        self.size = None                # the client's framebuffer size
        self.divisor = 1
        self.sent = None                # the picture the client has (at its size)
        self.sent_serial = -1
        self.key_announced = False
        self.bytes_sent = 0
        self.updates = 0
        self.streams = [zlib.compressobj(2), zlib.compressobj(6)]   # 0 copy filter, 1 palette
        super().__init__()

    # Input of the client ----------------------------------------------------------

    def _protocol(self):
        self.write(VERSION)
        major, minor = _version((yield 12))
        if major != 3:
            raise ProtocolError("unsupported version")
        if minor >= 7:
            self.write(b"\x01\x01")             # one security type: None
            if (yield 1) != b"\x01":
                raise ProtocolError("security type refused")
            if minor >= 8:
                self.write(struct.pack(">I", 0))
        else:
            self.write(struct.pack(">I", 1))
        yield 1                                 # ClientInit (shared flag)
        self.wants_init = True
        self.pump()
        while True:
            kind = (yield 1)[0]
            if kind == 0:
                self._set_pixel_format((yield 19)[3:])
            elif kind == 2:
                count = struct.unpack(">xH", (yield 3))[0]
                data = (yield 4 * count) if count else b""
                self._set_encodings(struct.unpack(f">{count}i", data))
            elif kind == 3:
                incremental, _x, _y, _w, _h = struct.unpack(">BHHHH", (yield 9))
                if self.request is None or not incremental:
                    self.request = bool(incremental)
                self.pump()
            elif kind == 4:
                down, keysym = struct.unpack(">B2xI", (yield 7))
                self._key(bool(down), keysym, None)
            elif kind == 5:
                mask, x, y = struct.unpack(">BHH", (yield 5))
                if self.on_pointer and self.size:
                    self.on_pointer(mask, min(x, self.size[0] - 1) * self.divisor,
                                    min(y, self.size[1] - 1) * self.divisor)
            elif kind == 6:
                length = struct.unpack(">3xI", (yield 7))[0]
                if length > MAX_CUT_TEXT:
                    raise ProtocolError("clipboard text too long")
                if length:
                    yield length                # no clipboard: dropped
            elif kind == 255:
                if (yield 1) != b"\x00":
                    raise ProtocolError("unsupported QEMU message")
                down, keysym, keycode = struct.unpack(">HII", (yield 10))
                self._key(bool(down), keysym, keycode)
            else:
                raise ProtocolError(f"unsupported message {kind}")

    def _key(self, down, keysym, keycode):
        if self.on_key:
            self.on_key(down, keysym, keycode)

    def _set_pixel_format(self, data):
        bpp, _depth, big, true_colour, rmax, gmax, bmax, rs, gs, bs = struct.unpack(">BBBBHHHBBB3x", data)
        if bpp != 32 or not true_colour or (rmax, gmax, bmax) != (255, 255, 255):
            raise ProtocolError("unsupported pixel format (32 bits true colour only)")
        self.client_format = None if (big, rs, gs, bs) == (0, 16, 8, 0) else (big, rs, gs, bs)
        self.sent = None                        # everything again in the new format

    def _set_encodings(self, encodings):
        self.encodings = set(encodings)
        levels = [e for e in encodings if e in QUALITY_LEVELS]
        self.quality_level = levels[0] + 32 if levels else None

    # Output --------------------------------------------------------------------------

    def set_frame(self, frame, width, height):
        """A new picture of the screen: BGRx, width * 4 bytes a row."""
        self.frame = (normalize(frame), width, height)
        self.frame_serial += 1

    def pump(self):
        if self.frame is None:
            return
        frame, width, height = self.frame
        if self.wants_init:
            self.wants_init = False
            self.size = (width, height)
            name = self.name.encode()
            self.write(struct.pack(">HH", width, height) + PIXEL_FORMAT + struct.pack(">I", len(name)) + name)
            self.initialised = True
            return
        if not self.initialised or self.request is None:
            return
        self.budget.update()
        full = not self.request
        if not full and (self.frame_serial == self.sent_serial or not self.budget.may_send()):
            return
        # A complete picture the client asked for keeps to the budget too
        # (after the first): the client shows its last picture meanwhile.
        if full and self.bytes_sent and not self.budget.may_send():
            return
        divisor = self.budget.divisor if DESKTOP_SIZE in self.encodings else 1
        if divisor != 1:
            frame, width, height = downscale(frame, width, height)
        if (width, height) != self.size:
            if DESKTOP_SIZE not in self.encodings:
                raise ProtocolError("the screen size changed and the client cannot follow")
            # An update of its own, nothing else in it (rfbproto, DesktopSize).
            self.size, self.divisor, self.sent = (width, height), divisor, None
            self.request = None
            self._send_update([struct.pack(">HHHHi", 0, 0, width, height, DESKTOP_SIZE)], staged=False)
            return
        self.divisor = divisor
        rects = []
        if QEMU_KEY in self.encodings and not self.key_announced:
            self.key_announced = True
            rects.append(struct.pack(">HHHHi", 0, 0, 0, 0, QEMU_KEY))
        tiles = changed_tiles(frame, None if full else self.sent, width, height)
        self.sent_serial = self.frame_serial
        if not tiles and not rects and not full:
            return
        rects += self._encode(frame, width, height, tiles)
        self.sent = frame
        self.request = None
        self._send_update(rects, staged=not full)

    def _send_update(self, rects, staged):
        data = struct.pack(">BxH", 0, len(rects)) + b"".join(rects)
        self.write(data)
        self.bytes_sent += len(data)
        self.updates += 1
        self.budget.record(len(data), staged)

    def _encode(self, frame, width, height, tiles):
        stride = width * 4
        tight = TIGHT in self.encodings
        lossy = tight and self.jpeg is not None and self.quality_level is not None
        # Each tile: lossless (few colours: text, lines, flat areas) or photo.
        kinds = {}
        for tx, ty in tiles:
            x, y = tx * TILE, ty * TILE
            w, h = min(TILE, width - x), min(TILE, height - y)
            photo = lossy and len(set(memoryview(crop(frame, stride, x, y, w, h)).cast("I"))) > PALETTE_MAX
            kinds[(tx, ty)] = "photo" if photo else "lossless"
        out = []
        for tx0, ty0, tx1, ty1, kind in merge(kinds, MAX_TIGHT_WIDTH // TILE):
            x, y = tx0 * TILE, ty0 * TILE
            w, h = min(width, tx1 * TILE) - x, min(height, ty1 * TILE) - y
            pixels = crop(frame, stride, x, y, w, h)
            if not tight:
                out.append(struct.pack(">HHHHi", x, y, w, h, RAW) + self._raw(pixels))
            else:
                out.append(struct.pack(">HHHHi", x, y, w, h, TIGHT) + self._tight(pixels, w, h, kind == "photo"))
        return out

    def _raw(self, pixels):
        if self.client_format is None:
            return pixels
        big, rs, gs, bs = self.client_format
        order = ">" if big else "<"
        values = memoryview(pixels).cast("I")
        return struct.pack(f"{order}{len(values)}I",
                           *(((v >> 16 & 255) << rs) | ((v >> 8 & 255) << gs) | ((v & 255) << bs) for v in values))

    def _tight(self, pixels, w, h, photo):
        if photo:
            quality = min(self.budget.quality, 10 + 10 * self.quality_level)
            data = self.jpeg(bytes(bgrx_to_rgb(pixels)), w, h, quality)
            return b"\x90" + compact_length(len(data)) + data
        values = memoryview(pixels).cast("I")
        colours = set(values)
        if len(colours) == 1:
            return b"\x80" + bytes(bgrx_to_rgb(pixels[:4]))
        if len(colours) <= PALETTE_MAX:
            palette = sorted(colours)
            if len(palette) == 2:
                # Two colours would be one bit a pixel; a third (unused) entry
                # keeps it at one byte a pixel.
                palette.append(0)
            index = {colour: i for i, colour in enumerate(palette)}
            data = bytes(map(index.__getitem__, values))
            head = bytes([0x50, 1, len(palette) - 1]) + bytes(bgrx_to_rgb(struct.pack(f"<{len(palette)}I", *palette)))
            return head + self._zlib(1, data)
        return b"\x00" + self._zlib(0, bytes(bgrx_to_rgb(pixels)))

    def _zlib(self, stream, data):
        if len(data) < 12:
            return data
        compressed = self.streams[stream].compress(data) + self.streams[stream].flush(zlib.Z_SYNC_FLUSH)
        return compact_length(len(compressed)) + compressed


def merge(kinds, max_tiles):
    """Rectangles of tiles of one kind: runs along a row of tiles, then runs
    of the same columns in the rows below. Yields (tx0, ty0, tx1, ty1, kind)
    with tx1, ty1 exclusive."""
    rows = collections.defaultdict(list)
    for (tx, ty), kind in kinds.items():
        rows[ty].append((tx, kind))
    open_rects = {}
    for ty in sorted(rows):
        runs = []
        for tx, kind in sorted(rows[ty]):
            if runs and runs[-1][1] == tx and runs[-1][2] == kind and tx - runs[-1][0] < max_tiles:
                runs[-1][1] = tx + 1
            else:
                runs.append([tx, tx + 1, kind])
        still_open = {}
        for tx0, tx1, kind in runs:
            rect = open_rects.pop((tx0, tx1, kind), None)
            if rect and rect[3] == ty:
                rect[3] = ty + 1
            else:
                if rect:
                    yield tuple(rect)
                rect = [tx0, ty, tx1, ty + 1, kind]
            still_open[(tx0, tx1, kind)] = rect
        for rect in open_rects.values():
            yield tuple(rect)
        open_rects = still_open
    for rect in open_rects.values():
        yield tuple(rect)


# --- Client ------------------------------------------------------------------------

class Client(_Parser):
    """The controlling side of one large view.

    write(bytes) sends; on_size(width, height) is called for a new
    framebuffer size, on_update() after each complete update; decode_jpeg(data)
    returns (rgb_bytes, width, height). The picture is self.framebuffer: BGRx,
    width * 4 bytes a row.
    """

    ENCODINGS = (TIGHT, RAW, DESKTOP_SIZE, QEMU_KEY, -24)   # JPEG quality level 8

    def __init__(self, write, decode_jpeg, on_size=None, on_update=None, encodings=None):
        self.write, self.decode_jpeg = write, decode_jpeg
        self.encodings = encodings or self.ENCODINGS
        self.on_size, self.on_update = on_size, on_update
        self.width = self.height = 0
        self.framebuffer = bytearray()
        # False after a new size until a complete picture has come: the
        # framebuffer is black meanwhile, and on_update() is not called, so
        # the caller keeps showing its last picture.
        self.complete = False
        self.full_requested = False
        self.name = ""
        self.keycodes = False          # the server wants QEMU extended key events
        self.streams = [None] * 4
        self.bytes_received = 0
        self.updates = 0
        super().__init__()

    def feed(self, data):
        self.bytes_received += len(data)
        super().feed(data)

    def _protocol(self):
        _version((yield 12))
        self.write(VERSION)
        count = (yield 1)[0]
        if count == 0:
            length = struct.unpack(">I", (yield 4))[0]
            if length > MAX_CUT_TEXT:
                raise ProtocolError("refused")
            raise ProtocolError("refused: " + (yield length).decode(errors="replace"))
        if 1 not in (yield count):
            raise ProtocolError("the server wants a password")
        self.write(b"\x01")
        if struct.unpack(">I", (yield 4))[0] != 0:
            raise ProtocolError("security failed")
        self.write(b"\x01")                    # ClientInit: shared
        width, height = struct.unpack(">HH", (yield 4))
        if (yield 16) != PIXEL_FORMAT:
            raise ProtocolError("unexpected pixel format")
        length = struct.unpack(">I", (yield 4))[0]
        if length > MAX_CUT_TEXT:
            raise ProtocolError("name too long")
        self.name = (yield length).decode(errors="replace") if length else ""
        self._resize(width, height)
        self.write(struct.pack(f">BxH{len(self.encodings)}i", 2, len(self.encodings), *self.encodings))
        self.request(False)
        while True:
            kind = (yield 1)[0]
            if kind == 0:
                count = struct.unpack(">xH", (yield 3))[0]
                resized = painted = False
                for _ in range(count):
                    x, y, w, h, encoding = struct.unpack(">HHHHi", (yield 12))
                    if encoding == DESKTOP_SIZE:
                        self._resize(w, h)
                        resized = True
                    elif encoding == QEMU_KEY:
                        self.keycodes = True
                    elif encoding in (RAW, TIGHT):
                        if x + w > self.width or y + h > self.height:
                            raise ProtocolError("rectangle outside the picture")
                        if encoding == RAW:
                            pixels = (yield w * h * 4) if w * h else b""
                        else:
                            pixels = yield from self._tight(w, h)
                        self._put(x, y, w, h, pixels)
                        painted = True
                    else:
                        raise ProtocolError(f"unexpected encoding {encoding}")
                self.updates += 1
                if painted and not resized and not self.complete and self.full_requested:
                    self.complete = True   # the answer to the request for everything
                if self.complete and self.on_update:
                    self.on_update()
                self.request(not resized)
            elif kind == 2:
                pass                           # Bell
            elif kind == 3:
                length = struct.unpack(">3xI", (yield 7))[0]
                if length > MAX_CUT_TEXT:
                    raise ProtocolError("clipboard text too long")
                if length:
                    yield length
            else:
                raise ProtocolError(f"unexpected message {kind}")

    def _length(self):
        n, shift = 0, 0
        for i in range(3):
            byte = (yield 1)[0]
            n |= (byte & (0x7f if i < 2 else 0xff)) << shift
            shift += 7
            if i < 2 and not byte & 0x80:
                break
        return n

    def _tight(self, w, h):
        control = (yield 1)[0]
        for stream in range(4):
            if control & (1 << stream):
                self.streams[stream] = None
        method = control >> 4
        if method == 0x8:
            return rgb_to_bgrx((yield 3) * (w * h))
        if method == 0x9:
            data = yield (yield from self._length())
            if jpeg_size(data) != (w, h):
                raise ProtocolError("not a JPEG of the right size")
            try:
                rgb, jw, jh = self.decode_jpeg(data)
            except Exception as error:  # noqa: BLE001 - whatever the caller's decoder raises
                raise ProtocolError(f"unreadable JPEG: {error}") from None
            if (jw, jh) != (w, h) or len(rgb) != w * h * 3:
                raise ProtocolError("JPEG of the wrong size")
            return rgb_to_bgrx(rgb)
        if method & 0x8:
            raise ProtocolError("unsupported Tight method")
        stream = method & 0x3
        filter_id = (yield 1)[0] if method & 0x4 else 0
        if filter_id == 0:
            data = yield from self._zlib(stream, w * h * 3)
            return rgb_to_bgrx(data)
        if filter_id == 1:
            colours = (yield 1)[0] + 1
            palette = yield colours * 3
            if colours == 2:
                raise ProtocolError("one-bit palettes are not supported")
            index = yield from self._zlib(stream, w * h)
            planes = []
            for channel in (2, 1, 0):
                table = bytes(palette[i * 3 + channel] if i < colours else 0 for i in range(256))
                planes.append(index.translate(table))
            out = bytearray(w * h * 4)
            out[0::4], out[1::4], out[2::4] = planes
            out[3::4] = b"\xff" * (w * h)
            return out
        raise ProtocolError(f"unsupported Tight filter {filter_id}")

    def _zlib(self, stream, size):
        if size < 12:
            return (yield size) if size else b""
        compressed = yield (yield from self._length())
        if self.streams[stream] is None:
            self.streams[stream] = zlib.decompressobj()
        try:
            data = self.streams[stream].decompress(compressed, size)
        except zlib.error as error:
            raise ProtocolError(f"zlib data: {error}") from None
        if len(data) != size:
            raise ProtocolError("zlib data of the wrong size")
        return data

    def _resize(self, width, height):
        if not (0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE and width * height <= MAX_PIXELS):
            raise ProtocolError(f"a picture of {width} x {height}")
        self.width, self.height = width, height
        self.framebuffer = bytearray(width * height * 4)
        self.complete = False
        if self.on_size:
            self.on_size(width, height)

    def _put(self, x, y, w, h, pixels):
        stride, row = self.width * 4, w * 4
        fb = self.framebuffer
        for r in range(h):
            start = (y + r) * stride + x * 4
            fb[start:start + row] = pixels[r * row:(r + 1) * row]

    # Requests and input --------------------------------------------------------------

    def request(self, incremental=True):
        self.full_requested = not incremental
        self.write(struct.pack(">BBHHHH", 3, int(incremental), 0, 0, self.width, self.height))

    def key(self, down, keysym, evdev=None):
        """A key; with its evdev keycode as a QEMU extended key event if the
        server asked for those."""
        xt = evdev_to_xt(evdev) if evdev is not None else None
        if self.keycodes and xt is not None:
            self.write(struct.pack(">BBHII", 255, 0, int(down), keysym, xt))
        else:
            self.write(struct.pack(">BBxxI", 4, int(down), keysym))

    def pointer(self, mask, x, y):
        x = max(0, min(self.width - 1, int(x)))
        y = max(0, min(self.height - 1, int(y)))
        self.write(struct.pack(">BBHH", 5, mask, x, y))
