#!/usr/bin/python3
"""TEST ONLY: what the app Klassenraum takes from another device: overview
pictures (goldfish_classroom.thumb_ok), the large view (goldfish_rfb.Client)
and messages (goldfish_classroom.Reader, goldfish-classroom-link). Needs only
Python; with GStreamer and GTK (in the image) also the real pictures.
Prints PASS or FAIL lines; exits 1 if a check failed."""

import importlib.machinery
import importlib.util
import json
import os
import resource
import struct
import sys
import tempfile
import threading
import tracemalloc
import zlib

here = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(here, ".."), os.path.join(here, "../../system/usr/lib/goldfish")]
import goldfish_classroom as gc  # noqa: E402
import goldfish_rfb as rfb  # noqa: E402

failed = []


def check(ok, text):
    print(("PASS: " if ok else "FAIL: ") + text, flush=True)
    if not ok:
        failed.append(text)


def refuses(work, error=gc.ProtocolError):
    try:
        work()
    except error as e:
        return str(e)
    except Exception as e:  # noqa: BLE001
        print(f"   {type(e).__name__}: {e}")
    return ""


# --- Overview pictures ---------------------------------------------------------------

def webp(kind, body):
    chunk = kind + struct.pack("<I", len(body)) + body
    return b"RIFF" + struct.pack("<I", len(chunk) + 4) + b"WEBP" + chunk


def vp8(w, h):
    return webp(b"VP8 ", b"\x10\0\0\x9d\x01\x2a" + struct.pack("<HH", w, h) + bytes(40))


def vp8x(w, h, flags=0):
    return webp(b"VP8X", bytes([flags, 0, 0, 0]) + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little"))


def vp8l(w, h):
    return webp(b"VP8L", b"\x2f" + struct.pack("<I", w - 1 | (h - 1) << 14) + bytes(20))


check([gc.webp_size(f(480, 270)) for f in (vp8, vp8l, vp8x)] == [(480, 270)] * 3, "the size of the three kinds of WebP")
check(gc.thumb_ok(vp8(480, 1066)) and not gc.thumb_ok(vp8(480, 2049)) and not gc.thumb_ok(vp8x(1 << 24, 1 << 24)),
      "a picture for the overview is at most 2048 pixels high and wide")
check(not gc.thumb_ok(vp8(0, 10)) and not gc.thumb_ok(vp8x(480, 270, 2)), "no empty picture, no animation")
check(not gc.thumb_ok(vp8(480, 270) + bytes(gc.MAX_THUMB_BYTES)), "at most 1 MiB")
others = {"PNG": b"\x89PNG\r\n\x1a\n", "JPEG": b"\xff\xd8\xff\xe0", "TIFF": b"II*\0", "GIF": b"GIF89a", "SVG": b"<svg ",
          "HEIF": b"\0\0\0\x18ftypheic", "empty": b"", "RIFF": b"RIFF\x20\0\0\0WAVE"}
check(not any(gc.thumb_ok(head + bytes(100)) or gc.thumb_ok(head) for head in others.values()),
      "nothing else goes to the picture loader: " + ", ".join(others))
check(not any(gc.thumb_ok(vp8(480, 270)[:n]) for n in range(60)), "no cut picture")

# --- The large view ------------------------------------------------------------------


def start(width, height):
    """What the server sends until its pictures begin."""
    return rfb.VERSION + b"\x01\x01" + bytes(4) + struct.pack(">HH", width, height) + rfb.PIXEL_FORMAT + bytes(4)


def client(width=64, height=64, decoded=None):
    calls = []

    def decode(data):
        calls.append(data)
        return decoded(data) if decoded else (bytes(width * height * 3), width, height)
    c = rfb.Client(lambda _data: None, decode)
    c.feed(start(width, height))
    return c, calls


def rectangle(w, h, encoding, data=b""):
    return struct.pack(">BxHHHHHi", 0, 1, 0, 0, w, h, encoding) + data


def jpeg(w, h, sof=0xc0, before=b"\xff\xe0\x00\x10" + bytes(14), bits=8):
    return b"\xff\xd8" + before + struct.pack(">BBHBHHB", 0xff, sof, 17, bits, h, w, 3) + bytes(10)


def tight_jpeg(w, h, data):
    return rectangle(w, h, rfb.TIGHT, b"\x90" + rfb.compact_length(len(data)) + data)


resource.setrlimit(resource.RLIMIT_AS, (3 << 30, resource.getrlimit(resource.RLIMIT_AS)[1]))
tracemalloc.start()
for size in ((65535, 65535), (16385, 1), (0, 100), (16384, 16384)):
    first = refuses(lambda s=size: client(*s), rfb.ProtocolError)
    later = refuses(lambda s=size: client()[0].feed(rectangle(*s, rfb.DESKTOP_SIZE)), rfb.ProtocolError)
    check("a picture of" in first and "a picture of" in later, f"a screen of {size[0]} x {size[1]} is refused")
check(tracemalloc.get_traced_memory()[1] < 5_000_000, "and nothing is kept free for it")
tracemalloc.stop()
c, _ = client(7680, 4320)
c.feed(rectangle(3840, 2160, rfb.DESKTOP_SIZE))
check((c.width, c.height, len(c.framebuffer)) == (3840, 2160, 3840 * 2160 * 4), "8K and 4K are taken")

c, calls = client()
c.feed(tight_jpeg(64, 64, jpeg(64, 64)))
check(len(calls) == 1 and c.updates == 1, "a JPEG of the rectangle's size is decoded")
for name, data in {"another size": jpeg(65, 64), "a huge one": jpeg(65535, 65535), "12 bits": jpeg(64, 64, bits=12),
                   "lossless JPEG": jpeg(64, 64, 0xc3), "arithmetic coding": jpeg(64, 64, 0xc9),
                   "no size": b"\xff\xd8\xff\xe0\xff\xff", "PNG": others["PNG"] + bytes(50), "TIFF": others["TIFF"] + bytes(50),
                   "WebP": vp8(64, 64), "SVG": b"<svg width='64'/>", "nothing": b""}.items():
    c, calls = client()
    check(refuses(lambda: c.feed(tight_jpeg(64, 64, data)), rfb.ProtocolError) and not calls, f"never decoded: {name}")


def broken(_data):
    raise ValueError("damaged")


c, _ = client(decoded=broken)
check("damaged" in refuses(lambda: c.feed(tight_jpeg(64, 64, jpeg(64, 64))), rfb.ProtocolError), "a damaged JPEG ends the view")
c, _ = client()
check(refuses(lambda: c.feed(rectangle(64, 64, rfb.TIGHT, b"\0" + rfb.compact_length(20) + b"x" * 20)), rfb.ProtocolError),
      "damaged zlib data ends the view")
check(refuses(lambda: rfb.Client(lambda _d: None, None).feed(start(64, 64)[:-4] + b"\xff" * 4), rfb.ProtocolError),
      "a name of 4 GB is refused")

# --- Messages ------------------------------------------------------------------------

deep = [b'{"a":' * n + b"1" + b"}" * n + b"\n" for n in (20, 900, 10000)] + [b'{"a":' + b"[" * 60000 + b"]" * 5 + b"}\n"]
check(all(refuses(lambda d=d: gc.Reader().feed(d)) for d in deep), "deeply nested messages are refused")
check(refuses(lambda: gc.Reader().feed(b'{"a":"' + b"x" * gc.MAX_HEADER + b'"}\n')), "a header over the limit is refused in one piece too")
state = {"type": "state", "kiosk_offers": {"pages": [{"address": "https://a.de", "name": "a"}]}}
check(gc.Reader().feed(gc.encode(state)) == [(state, None)], "the messages of the devices pass")

loader = importlib.machinery.SourceFileLoader("link", os.path.join(here, "../goldfish-classroom-link"))
link = importlib.util.module_from_spec(importlib.util.spec_from_loader("link", loader))
loader.exec_module(link)


def through_link(data):
    """What the app gets when the device r1-02 sends DATA."""
    out, ended = [], threading.Event()

    def emit(header, _payload=None):
        out.append(header)
        if header["type"] == "closed":
            ended.set()
    link.emit = emit
    with tempfile.NamedTemporaryFile() as f:
        f.write(data)
        f.flush()
        link.ssh_command = lambda *_a: ["cat", f.name]
        link.Connection("r1-02", "127.0.0.1", 1)
        ended.wait(10)
    return out


sent = through_link(gc.encode(state))
check([m["type"] for m in sent] == ["connected", "state", "closed"] and sent[1]["name"] == "r1-02", "the helper passes a state on")
for name, data in (("nested", deep[1]), ("unconfigured", gc.encode({"type": "unconfigured"})),
                   ("longer when written again", ('{"type":"state","user":"' + "ü" * 32000 + '"}\n').encode())):
    sent = through_link(data)
    check([m["type"] for m in sent] == ["connected", "closed"] or [m["type"] for m in sent] == ["closed"],
          f"a device that sends a message ({name}) is cut off, the others stay")

# --- The real pictures ---------------------------------------------------------------

try:
    import gi
    gi.require_version("Gst", "1.0")
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk, GLib, Gst
    Gst.init(None)
except (ImportError, ValueError):
    print("SKIP: the real pictures (needs GStreamer and GTK, as in the image)")
    sys.exit(1 if failed else 0)

with open(os.path.join(here, "../goldfish-classroom-capture"), encoding="utf-8") as f:
    source = f.read()
thumb = source[source.index('THUMB = ('):]
scope = {}
exec(thumb[:thumb.index("# The large view")], scope)  # noqa: S102 - the pipeline of this repository
for width, height in ((480, 270), (480, 768)):
    pipeline = Gst.parse_launch(f"videotestsrc num-buffers=1 ! video/x-raw,format=BGRx ! {scope['THUMB'].format(width=width, height=height)}")
    pipeline.set_state(Gst.State.PLAYING)
    data = bytes(pipeline.get_by_name("thumb").emit("pull-sample").get_buffer().extract_dup(0, 1 << 22))
    pipeline.set_state(Gst.State.NULL)
    texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
    check(gc.thumb_ok(data) and gc.webp_size(data) == (width, height) == (texture.get_width(), texture.get_height()),
          f"the pictures the devices make pass and GTK shows them ({data[12:16]}, {len(data)} bytes)")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402
pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(os.urandom(128 * 64 * 3)), GdkPixbuf.Colorspace.RGB, False, 8, 128, 64, 384)
for quality in ("10", "70"):
    data = pixbuf.save_to_bufferv("jpeg", ["quality"], [quality])[1]
    check(rfb.jpeg_size(bytes(data)) == (128, 64), f"the JPEG of the large view at quality {quality}")
sys.exit(1 if failed else 0)
