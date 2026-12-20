"""Showing the teacher's screen ("Bildschirm zeigen"): the sending side.

The reverse of the large view: goldfish-classroom-capture, started by the
app Klassenraum with --show in the teacher's own session, records the
teacher's screen and is the RFB server (goldfish_rfb.py) for every pupil
device at once; goldfish-classroom-viewer on each pupil device is the
client. View only: whatever a viewer sends as keys or pointer is dropped.

One picture for all. A large view encodes for its one client; here every
update is encoded once and the same bytes go to every viewer, so the work on
the teacher PC does not grow with the number of devices. For that an update
must not depend on what a viewer got before: Tight's zlib streams are reset
with every rectangle (the reset bits of its control byte, rfbproto), and the
viewers all use the encodings of rfb.Client. A viewer that is behind (its
connection has not taken the last update yet) keeps the set of tiles it
still needs and gets them, from the newest picture, when it can take them.

The update rate is limited for all together: at most UPDATES_PER_SECOND,
and after an update of N bytes the next one waits N / BYTES_PER_SECOND, so
that no viewer gets more than BYTES_PER_SECOND on average. A still screen
sends nothing; text and flat areas are lossless at any rate, photos JPEG of
quality JPEG_QUALITY.

The viewers' connections: the app's root helper goldfish-classroom-link
connects each pupil device's SSH connection (command "view show") to the
socket this side listens on in the teacher's runtime directory
(goldfish_classroom.show_socket()). Only root
is served there (SO_PEERCRED), that is the helper, which only the classroom
permission starts: nothing on the network and no other program of the
session reaches it.
"""

import os
import socket
import struct
import time
import zlib

from gi.repository import GLib

import goldfish_rfb as rfb

UPDATES_PER_SECOND = 4
BYTES_PER_SECOND = 250_000      # 2 Mbit/s for each viewer, on average
JPEG_QUALITY = 80
# A viewer that has not taken an update after this long is too slow or
# gone: its connection ends (the app connects it again in full screen).
STALLED_SECONDS = 20
PUMP_MS = 50
ALL = "all"


class _Quality:
    """The fixed JPEG quality, where rfb.Server has its budget."""
    quality = JPEG_QUALITY
    divisor = 1


class Encoder(rfb.Server):
    """Encodes updates that any viewer can read at any time: rfb.Server's
    Tight, with both zlib streams reset in every rectangle."""

    def __init__(self, jpeg):
        super().__init__(lambda _data: None, jpeg=jpeg, budget=_Quality())
        self.encodings = set(rfb.Client.ENCODINGS)
        self.quality_level = 9

    def _zlib(self, stream, data):
        if len(data) < 12:
            return data
        compressor = zlib.compressobj(6 if stream else 2)
        compressed = compressor.compress(data) + compressor.flush(zlib.Z_SYNC_FLUSH)
        return rfb.compact_length(len(compressed)) + compressed

    def _tight(self, pixels, w, h, photo):
        data = super()._tight(pixels, w, h, photo)
        if data[0] in (0x00, 0x50):         # zlib, stream 0 or 1: reset it first
            data = bytes([data[0] | (1 << (data[0] >> 4 & 3))]) + data[1:]
        return data

    def update(self, frame, width, height, tiles):
        rects = self._encode(frame, width, height, tiles)
        return struct.pack(">BxH", 0, len(rects)) + b"".join(rects)


class Viewer(rfb.Server):
    """One pupil device: rfb.Server's handshake and parsing; the pictures
    come from the Broadcast."""

    def __init__(self, write, name):
        super().__init__(write, name=name)
        self.dirty = ALL            # the tiles it still needs, or ALL
        self.idle = True            # its connection has taken everything written

    def pump(self):
        pass                        # the Broadcast sends

    def wants(self):
        return self.initialised and self.request is not None and self.idle

    def send(self, data):
        self.request = None
        self.idle = False
        self.bytes_sent += len(data)
        self.updates += 1
        self.write(data)


class Broadcast:
    """The teacher's screen for all viewers: set_frame() with every new
    picture, pump() on a timer and whenever a viewer wrote or asked."""

    def __init__(self, jpeg, clock=time.monotonic):
        self.encoder = Encoder(jpeg)
        self.clock = clock
        self.viewers = []
        self.frame = None           # (BGRx, width, height), the newest picture
        self.serial = 0
        self.compared = None        # the picture the viewers' tiles refer to
        self.compared_serial = -1
        self.next_time = 0.0
        self.updates = self.bytes_encoded = self.bytes_sent = 0

    def set_frame(self, frame, width, height):
        self.frame = (rfb.normalize(frame), width, height)
        self.serial += 1

    def add(self, viewer):
        self.viewers.append(viewer)

    def remove(self, viewer):
        if viewer in self.viewers:
            self.viewers.remove(viewer)

    def pump(self):
        if self.frame is None:
            return
        frame, width, height = self.frame
        for viewer in self.viewers:
            if viewer.wants_init:
                viewer.wants_init = False
                viewer.size = (width, height)
                name = viewer.name.encode()
                viewer.write(struct.pack(">HH", width, height) + rfb.PIXEL_FORMAT
                             + struct.pack(">I", len(name)) + name)
                viewer.initialised = True
        now = self.clock()
        if now < self.next_time:
            return
        if self.serial != self.compared_serial:
            same_size = self.compared is not None and len(self.compared) == len(frame)
            tiles = rfb.changed_tiles(frame, self.compared if same_size else None, width, height)
            self.compared, self.compared_serial = frame, self.serial
            for viewer in self.viewers:
                if viewer.dirty is not ALL:
                    viewer.dirty.update(tiles)
        groups = {}
        for viewer in self.viewers:
            if not viewer.wants():
                continue
            if rfb.TIGHT not in viewer.encodings or rfb.DESKTOP_SIZE not in viewer.encodings:
                raise rfb.ProtocolError("a viewer without Tight or DesktopSize")
            if viewer.size != (width, height):
                # An update of its own (rfbproto, DesktopSize); then everything.
                viewer.size, viewer.dirty = (width, height), ALL
                viewer.send(struct.pack(">BxHHHHHi", 0, 1, 0, 0, width, height, rfb.DESKTOP_SIZE))
            elif viewer.dirty is ALL:
                groups.setdefault(ALL, []).append(viewer)
            elif viewer.dirty:
                groups.setdefault(frozenset(viewer.dirty), []).append(viewer)
        largest = 0
        for tiles, viewers in groups.items():
            if tiles is ALL:
                tiles = rfb.changed_tiles(frame, None, width, height)
            data = self.encoder.update(frame, width, height, sorted(tiles))
            self.updates += 1
            self.bytes_encoded += len(data)
            largest = max(largest, len(data))
            for viewer in viewers:
                viewer.dirty = set()
                viewer.send(data)
                self.bytes_sent += len(data)
        if groups:
            self.next_time = now + max(1 / UPDATES_PER_SECOND, largest / BYTES_PER_SECOND)


# --- The connections (goldfish-classroom-capture --show) ---------------------------------

class Connection:
    """A viewer's connection: a socket the root helper connected."""

    def __init__(self, sender, sock):
        self.sender, self.sock = sender, sock
        self.out = bytearray()
        self.write_id = 0
        self.busy_since = None
        sock.setblocking(False)
        self.read_id = GLib.io_add_watch(sock.fileno(), GLib.PRIORITY_DEFAULT,
                                         GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.on_read)
        self.viewer = Viewer(self.write, socket.gethostname())  # writes its version at once

    def write(self, data):
        self.out += data
        if self.busy_since is None:
            self.busy_since = time.monotonic()
        if not self.write_id:
            self.write_id = GLib.io_add_watch(self.sock.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_OUT,
                                              self.on_write)

    def on_write(self, _fd, _condition):
        try:
            sent = self.sock.send(self.out)
        except BlockingIOError:
            return True
        except OSError:
            self.write_id = 0
            self.close()
            return False
        del self.out[:sent]
        if self.out:
            return True
        self.write_id = 0
        self.busy_since = None
        self.viewer.idle = True
        return False

    def on_read(self, _fd, _condition):
        try:
            data = self.sock.recv(65536)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        if not data:
            self.read_id = 0
            self.close()
            return False
        try:
            self.viewer.feed(data)
        except rfb.ProtocolError as error:
            self.sender.log(f"viewer closed: {error}")
            self.read_id = 0
            self.close()
            return False
        return True

    def stalled(self):
        return self.busy_since is not None and time.monotonic() - self.busy_since > STALLED_SECONDS

    def close(self):
        if self.sock is None:
            return
        for source in (self.read_id, self.write_id):
            if source:
                GLib.source_remove(source)
        self.read_id = self.write_id = 0
        self.sock.close()
        self.sock = None
        self.sender.closed(self)


class Sender:
    """Listens for the viewers' connections and feeds the Broadcast.
    on_count(n) is called when the number of viewers changes."""

    def __init__(self, path, jpeg, on_count, log):
        self.path, self.on_count, self.log = path, on_count, log
        self.broadcast = Broadcast(jpeg)
        self.connections = []
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        old = os.umask(0o177)
        try:
            self.server.bind(path)
        finally:
            os.umask(old)
        self.server.listen(64)
        GLib.io_add_watch(self.server.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN, self.on_accept)
        GLib.timeout_add(PUMP_MS, self.pump)

    def on_accept(self, _fd, _condition):
        sock, _ = self.server.accept()
        pid, uid, _gid = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                             struct.calcsize("3i")))
        if uid != 0:
            self.log(f"connection of uid {uid} (pid {pid}) refused: only the root helper is served")
            sock.close()
            return True
        connection = Connection(self, sock)
        self.connections.append(connection)
        self.broadcast.add(connection.viewer)
        self.on_count(len(self.connections))
        return True

    def closed(self, connection):
        if connection in self.connections:
            self.connections.remove(connection)
            self.broadcast.remove(connection.viewer)
            viewer = connection.viewer
            self.log(f"viewer ended: {viewer.bytes_sent} bytes in {viewer.updates} updates")
            self.on_count(len(self.connections))

    def frame(self, frame, width, height):
        self.broadcast.set_frame(frame, width, height)
        self.pump()

    def pump(self):
        for connection in list(self.connections):
            if connection.stalled():
                self.log("viewer closed: it took no picture for too long")
                connection.close()
        try:
            self.broadcast.pump()
        except rfb.ProtocolError as error:
            self.log(f"show: {error}")
            for connection in list(self.connections):
                connection.close()
        return True

    def close(self):
        for connection in list(self.connections):
            connection.close()
        self.server.close()
        try:
            os.unlink(self.path)
        except OSError:
            pass
