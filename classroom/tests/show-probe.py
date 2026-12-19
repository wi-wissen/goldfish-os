#!/usr/bin/python3
"""TEST ONLY: tools for the checks of "Bildschirm zeigen" (container and VM
test). Not part of the image.

    show-probe.py viewers N SECONDS SOCKET [PID]
        As root on the teacher PC: N viewers connect to the sending side's
        socket (as the root helper does for the devices), take its updates
        without decoding them, and report as JSON what each got and, with
        PID (the sending side's process), how much processor time it used
        ("cpu": share of one core), second by second in "per_second".
    show-probe.py sender SECONDS
        In a session: the sending side alone (goldfish-classroom-capture
        --show), as the app starts it, for SECONDS.
    show-probe.py text WORD [SECONDS]
        In a session: a maximised window with WORD in large letters; the
        text of /tmp/show-probe.word replaces it (first line large, the
        other lines smaller).
    show-probe.py scroll SECONDS
        In a session: a maximised window full of text that scrolls a few
        lines four times a second.
"""

import json
import os
import socket
import sys
import time

for lib in ("/usr/lib/goldfish", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")):
    if os.path.exists(os.path.join(lib, "goldfish_rfb.py")):
        sys.path.insert(0, lib)
        break
import goldfish_rfb as rfb  # noqa: E402


class Skipper(rfb.Client):
    """rfb.Client that reads the updates without decoding the pictures."""

    def _resize(self, width, height):
        self.width, self.height = width, height
        self.complete = False

    def _put(self, x, y, w, h, pixels):
        pass

    def _tight(self, w, h):
        method = (yield 1)[0] >> 4
        if method == 0x8:
            yield 3
        elif method == 0x9:
            yield (yield from self._length())
        else:
            size = w * h * 3
            if method & 0x4 and (yield 1)[0] == 1:
                yield ((yield 1)[0] + 1) * 3
                size = w * h
            yield size if size < 12 else (yield from self._length())
        return b""


def cpu_seconds(pid):
    with open(f"/proc/{pid}/stat", encoding="ascii") as f:
        fields = f.read().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


def viewers(count, seconds, path, pid=None):
    import selectors
    selector = selectors.DefaultSelector()
    clients = []
    for _ in range(count):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.connect(path)
        client = Skipper(sock.sendall, None)
        client.sock, client.ticks = sock, []
        clients.append(client)
        selector.register(sock, selectors.EVENT_READ, client)
    start = time.monotonic()
    cpu = cpu_seconds(pid) if pid else 0
    marks = []          # (seconds, cpu seconds) once a second
    errors = []
    while time.monotonic() - start < seconds:
        for key, _ in selector.select(0.2):
            client = key.data
            try:
                data = client.sock.recv(1 << 20)
                if not data:
                    raise OSError("closed")
                client.feed(data)
            except (OSError, rfb.ProtocolError) as error:
                errors.append(str(error))
                selector.unregister(client.sock)
        now = time.monotonic() - start
        if len(marks) < int(now):
            marks.append((round(now, 2), round(cpu_seconds(pid) - cpu, 2) if pid else 0,
                          sum(c.bytes_received for c in clients)))
    per_second = [{"t": t, "cpu": round(c - (marks[i - 1][1] if i else 0), 2),
                   "bytes_each": round((b - (marks[i - 1][2] if i else 0)) / count)}
                  for i, (t, c, b) in enumerate(marks)]
    print(json.dumps({"viewers": count, "seconds": seconds, "size": [clients[0].width, clients[0].height],
                      "updates": [c.updates for c in clients], "bytes": [c.bytes_received for c in clients],
                      "cpu": round((cpu_seconds(pid) - cpu) / seconds, 3) if pid else None,
                      "per_second": per_second, "errors": errors[:5]}))


def window(kind, argument, seconds):
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib, Gtk
    Gtk.init()
    win = Gtk.Window(title="Zeigen")
    loop = GLib.MainLoop()
    if kind == "text":
        label = Gtk.Label()

        def update():
            try:
                with open("/tmp/show-probe.word", encoding="utf-8") as f:
                    word = f.read().strip() or argument
            except OSError:
                word = argument
            first, _, rest = word.partition("\n")
            label.set_markup(f'<span size="80000" weight="bold">{GLib.markup_escape_text(first)}</span>'
                             + (f'\n\n<span size="40000">{GLib.markup_escape_text(rest)}</span>' if rest else ""))
            return True
        update()
        GLib.timeout_add(300, update)
        label.set_justify(Gtk.Justification.CENTER)
        win.set_child(label)
    else:
        lines = [f"{n:04d} Der Goldfisch schwimmt durch Zeile {n} und liest dabei jedes Wort genau mit. "
                 f"{'abcdefghijklmnopqrstuvwxyz'[n % 26:]} {n * 7919 % 10007}" for n in range(4000)]
        view = Gtk.TextView(editable=False, monospace=True)
        view.get_buffer().set_text("\n".join(lines))
        scrolled = Gtk.ScrolledWindow(child=view)
        win.set_child(scrolled)

        def scroll():
            adjustment = scrolled.get_vadjustment()
            value = adjustment.get_value() + 57
            # Endless: at the end of the text it starts again from the top.
            adjustment.set_value(0 if value > adjustment.get_upper() - adjustment.get_page_size() else value)
            return True
        GLib.timeout_add(250, scroll)
    win.maximize()
    win.present()
    GLib.timeout_add(int(seconds * 1000), loop.quit)
    loop.run()


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["viewers"]:
        viewers(int(args[1]), float(args[2]), args[3], int(args[4]) if len(args) > 4 else None)
    elif args[:1] == ["sender"]:
        import subprocess
        ours, theirs = socket.socketpair()
        subprocess.Popen(["/usr/libexec/goldfish-classroom/goldfish-classroom-capture", "--show"],
                         pass_fds=(theirs.fileno(),), env={**os.environ, "GOLDFISH_CLASSROOM_FD": str(theirs.fileno())})
        time.sleep(float(args[1]))
    elif args[:1] == ["text"]:
        window("text", args[1], float(args[2]) if len(args) > 2 else 3600)
    elif args[:1] == ["scroll"]:
        window("scroll", None, float(args[1]))
    else:
        sys.exit(__doc__)
