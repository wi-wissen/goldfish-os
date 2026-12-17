"""RFB 3.8 (the VNC protocol) for the large view of the classroom management.

The pupil side (goldfish-classroom-capture) is the server, the app
Klassenraum the client. Both ends only ever run on Goldfish OS, behind the
SSH channel that authenticated the controlling device, so this is a small
part of the protocol (the community specification, rfbproto.rst):

    versions 3.3, 3.7, 3.8; security type None (the channel is already
    authenticated and encrypted); one pixel format for the server's pictures
    (32 bits, depth 24, little endian, red shift 16 = Mutter's BGRx); a
    client may ask for another true-colour format with 8 bits per colour.
    Encodings: Raw (0); pseudo-encodings DesktopSize (-223) and QEMU
    Extended Key Event (-258).
    Client messages: SetPixelFormat, SetEncodings, FramebufferUpdateRequest,
    KeyEvent, PointerEvent, ClientCutText (read and dropped), QEMU Extended
    Key Event.

No clipboard, no cursor pseudo-encoding (the pointer is part of the picture),
one monitor. The classes here do no input or output of their own: the caller
feeds received bytes and passes a function that writes, so that they can be
tested without a network or a screen.

The server sends the picture when it changed.
"""

import struct

VERSION = b"RFB 003.008\n"
RAW = 0
DESKTOP_SIZE, QEMU_KEY = -223, -258
MAX_CUT_TEXT = 1 << 20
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
    on_pointer(button_mask, x, y) get the input.
    Call set_frame() with every new picture and pump() whenever the output is
    written: it sends an update if the client asked for one and something
    changed.
    """

    def __init__(self, write, name="Goldfish"):
        self.write, self.name = write, name
        self.on_key = self.on_pointer = None
        self.encodings = set()
        self.client_format = None       # None: the server's own
        self.initialised = False        # ServerInit sent
        self.wants_init = False
        self.request = None             # (incremental) of the pending update request
        self.frame = None               # (normalized BGRx, width, height), full resolution
        self.frame_serial = 0
        self.size = None                # the client's framebuffer size
        self.sent = None                # the picture the client has (at its size)
        self.sent_serial = -1
        self.key_announced = False
        self.bytes_sent = 0
        self.updates = 0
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
                    self.on_pointer(mask, min(x, self.size[0] - 1), min(y, self.size[1] - 1))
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
        full = not self.request
        if not full and self.frame_serial == self.sent_serial:
            return
        if (width, height) != self.size:
            if DESKTOP_SIZE not in self.encodings:
                raise ProtocolError("the screen size changed and the client cannot follow")
            # An update of its own, nothing else in it (rfbproto, DesktopSize).
            self.size, self.sent = (width, height), None
            self.request = None
            self._send_update([struct.pack(">HHHHi", 0, 0, width, height, DESKTOP_SIZE)])
            return
        rects = []
        if QEMU_KEY in self.encodings and not self.key_announced:
            self.key_announced = True
            rects.append(struct.pack(">HHHHi", 0, 0, 0, 0, QEMU_KEY))
        self.sent_serial = self.frame_serial
        if self.sent == frame and not rects and not full:
            return
        rects.append(struct.pack(">HHHHi", 0, 0, width, height, RAW) + self._raw(frame))
        self.sent = frame
        self.request = None
        self._send_update(rects)

    def _send_update(self, rects):
        data = struct.pack(">BxH", 0, len(rects)) + b"".join(rects)
        self.write(data)
        self.bytes_sent += len(data)
        self.updates += 1

    def _raw(self, pixels):
        if self.client_format is None:
            return pixels
        big, rs, gs, bs = self.client_format
        order = ">" if big else "<"
        values = memoryview(pixels).cast("I")
        return struct.pack(f"{order}{len(values)}I",
                           *(((v >> 16 & 255) << rs) | ((v >> 8 & 255) << gs) | ((v & 255) << bs) for v in values))


# --- Client ------------------------------------------------------------------------

class Client(_Parser):
    """The controlling side of one large view.

    write(bytes) sends; on_size(width, height) is called for a new
    framebuffer size, on_update() after each complete update. The picture is self.framebuffer: BGRx,
    width * 4 bytes a row.
    """

    ENCODINGS = (RAW, DESKTOP_SIZE, QEMU_KEY)

    def __init__(self, write, on_size=None, on_update=None, encodings=None):
        self.write = write
        self.encodings = encodings or self.ENCODINGS
        self.on_size, self.on_update = on_size, on_update
        self.width = self.height = 0
        self.framebuffer = bytearray()
        self.name = ""
        self.keycodes = False          # the server wants QEMU extended key events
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
        self.name = (yield length).decode(errors="replace") if length else ""
        self._resize(width, height)
        self.write(struct.pack(f">BxH{len(self.encodings)}i", 2, len(self.encodings), *self.encodings))
        self.request(False)
        while True:
            kind = (yield 1)[0]
            if kind == 0:
                count = struct.unpack(">xH", (yield 3))[0]
                resized = False
                for _ in range(count):
                    x, y, w, h, encoding = struct.unpack(">HHHHi", (yield 12))
                    if encoding == DESKTOP_SIZE:
                        self._resize(w, h)
                        resized = True
                    elif encoding == QEMU_KEY:
                        self.keycodes = True
                    elif encoding == RAW:
                        if x + w > self.width or y + h > self.height:
                            raise ProtocolError("rectangle outside the picture")
                        pixels = (yield w * h * 4) if w * h else b""
                        self._put(x, y, w, h, pixels)
                    else:
                        raise ProtocolError(f"unexpected encoding {encoding}")
                self.updates += 1
                if self.on_update:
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

    def _resize(self, width, height):
        self.width, self.height = width, height
        self.framebuffer = bytearray(width * height * 4)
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
