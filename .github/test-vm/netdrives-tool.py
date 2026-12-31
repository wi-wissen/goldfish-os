#!/usr/bin/env python3
"""Finds things on screenshots for the VM test of "My files" (netdrives-test.sh).

    netdrives-tool.py dot SCREENSHOT.png green|grey
        Prints "x y", the middle of the indicator's dot in the taskbar at the
        bottom of the screen (green: signed in, grey: guest). Exit status 1
        if there is none.
    netdrives-tool.py text SCREENSHOT.png WORD [LEFT TOP RIGHT BOTTOM]
        Prints "x y", the middle of the first word on the screenshot (or in
        the given part of it) that starts with WORD (tesseract, German and
        English). Exit status 1 if it is not found.
    netdrives-tool.py exact SCREENSHOT WORD [LEFT TOP RIGHT BOTTOM]
        The same for a word that is exactly WORD.
    netdrives-tool.py contains SCREENSHOT TEXT [LEFT TOP RIGHT BOTTOM]
        The same for a word that contains TEXT (not an address).
    netdrives-tool.py count SCREENSHOT WORD [LEFT TOP RIGHT BOTTOM]
        Prints how often a word that starts with WORD is on the screenshot
        (the most any one size or contrast of the text recognition reads).
    netdrives-tool.py click QMP-SOCKET X Y
        Clicks at the point (of the 1920x1080 screen) with the USB tablet
        that netdrives-test.sh plugs into the VM: absolute
        positions through QEMU's QMP command input-send-event, so the click
        lands where it should whatever the pointer settings are.
    netdrives-tool.py rclick QMP-SOCKET X Y
        The same with the right button (a context menu).
    netdrives-tool.py move QMP-SOCKET X Y
        Only moves the pointer there.
    netdrives-tool.py scroll QMP-SOCKET X Y NOTCHES
        Moves the pointer there and turns the wheel down NOTCHES notches
        (up for a negative number).
    netdrives-tool.py hold QMP-SOCKET SECONDS HELD KEY...
        Holds the key HELD (a QEMU qcode, e.g. alt), presses and releases
        each KEY (e.g. tab) and releases HELD after SECONDS, as a person
        holding Alt+Tab. (HMP's "sendkey alt-tab N" waits N ms between
        every press and release, so Tab comes only after N ms.)
"""

import json
import socket
import subprocess
import time
import sys
import tempfile

from PIL import Image, ImageOps

DOTS = {"green": (0x2E, 0xC2, 0x7E), "grey": (0x9A, 0x99, 0x96)}


def find_dot(path, colour):
    """The middle of a round patch of about 10x10 pixels of the colour (the
    anti-aliased edges of text have such colours too, but only in thin
    strokes)."""
    image = Image.open(path).convert("RGB")
    width, height = image.size
    target = DOTS[colour]
    pixels = image.load()
    match = set()
    # The taskbar: the bottom 44 pixels (Dash to Panel's panel is 48 high).
    for y in range(height - 44, height):
        for x in range(width // 2, width):
            if all(abs(a - b) <= 14 for a, b in zip(pixels[x, y], target)):
                match.add((x, y))
    while match:
        stack = [match.pop()]
        part = []
        while stack:
            x, y = stack.pop()
            part.append((x, y))
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n in match:
                    match.remove(n)
                    stack.append(n)
        xs = [p[0] for p in part]
        ys = [p[1] for p in part]
        w, h = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        if 7 <= w <= 14 and 7 <= h <= 14 and len(part) >= 0.6 * w * h:
            x, y = (min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2
            # On the dark taskbar: dark beside the dot on both sides.
            if all(sum(pixels[x + dx, y]) < 180 for dx in (-w, w) if 0 <= x + dx < width):
                return x, y
    return None


def find_text(path, word, box=None, exact=False, inside=False):
    for _attempt, tokens in read_words(path, box):
        for text, x, y in tokens:
            # "contains" skips addresses (smb://user@server/...), which
            # the Network view shows below each name.
            if inside and ("/" in text or "@" in text):
                continue
            if text == word if exact else word in text if inside else text.startswith(word):
                return x, y
    return None


def count_text(path, word, box=None, exact=False):
    return max(sum(1 for text, _x, _y in tokens if (text == word if exact else text.startswith(word)))
               for _attempt, tokens in read_words(path, box))


def read_words(path, box=None):
    """For each size and contrast of the text recognition: (attempt, the
    words read as [(text, x, y)], x and y the middle on the screenshot)."""
    image = Image.open(path).convert("L")
    left0, top0 = 0, 0
    if box:
        left0, top0 = box[0], box[1]
        image = image.crop(box)
    # Text recognition misses some words at one size or contrast and finds
    # them at another: dark text on light windows, light text on the menus.
    # Last, light text on a light-grey highlight (the selected account on the
    # login screen): only the lightest pixels, dark on white.
    attempts = [(scale, version) for scale in (2, 3) for version in ("plain", "inverted")]
    attempts += [(2, 180), (2, 200)]
    for scale, kind in attempts:
        big = image.resize((image.width * scale, image.height * scale), Image.LANCZOS)
        if kind == "plain":
            versions = (big,)
        elif kind == "inverted":
            versions = (ImageOps.invert(big),)
        else:
            versions = (big.point(lambda v, t=kind: 0 if v > t else 255),)
        for version in versions:
            with tempfile.NamedTemporaryFile(suffix=".png") as f:
                version.save(f.name)
                tsv = subprocess.run(["tesseract", f.name, "-", "-l", "deu+eng", "tsv"],
                                     capture_output=True, text=True).stdout
            tokens = []
            for line in tsv.splitlines()[1:]:
                fields = line.split("\t")
                if len(fields) < 12 or not fields[11].strip():
                    continue
                left, top, w, h = (int(v) for v in fields[6:10])
                tokens.append((fields[11].strip(), left0 + (left + w // 2) // scale,
                               top0 + (top + h // 2) // scale))
            yield (scale, kind), tokens


def qmp_click(path, x, y, press=True, wheel=0, button="left"):
    def send(conn, command, arguments=None):
        message = {"execute": command}
        if arguments:
            message["arguments"] = arguments
        conn.sendall(json.dumps(message).encode() + b"\n")
        while True:  # skip events up to the answer
            answer = json.loads(reader.readline())
            if "return" in answer:
                return
            if "error" in answer:
                raise RuntimeError(f"{command}: {answer['error']}")

    def events(*evs):
        # Without "device": QEMU 8.2 to 10.2 abort when it looks the device up
        # among the consoles (qemu-fixed-text-console has no "device"); the
        # tablet is the only absolute pointer anyway.
        send(conn, "input-send-event", {"events": list(evs)})

    def abs_(axis, value, size):
        return {"type": "abs", "data": {"axis": axis, "value": round(value * 0x7FFF / (size - 1))}}

    def btn(down):
        return {"type": "btn", "data": {"button": button, "down": down}}

    with socket.socket(socket.AF_UNIX) as conn:
        conn.connect(path)
        reader = conn.makefile("r")
        json.loads(reader.readline())  # greeting
        send(conn, "qmp_capabilities")
        # From a pixel beside it: the VM's kernel does not report a position that
        # has not changed, and after a sign-out the new session's screen would
        # not know that the pointer is still where the last click was.
        events(abs_("x", x - 3 if x > 3 else x + 3, 1920), abs_("y", y, 1080))
        time.sleep(0.1)
        events(abs_("x", x, 1920), abs_("y", y, 1080))
        time.sleep(0.5)
        # Not "button": btn() below reads that name for the click.
        wheel_button = "wheel-down" if wheel > 0 else "wheel-up"
        for _ in range(abs(wheel)):
            events({"type": "btn", "data": {"button": wheel_button, "down": True}})
            events({"type": "btn", "data": {"button": wheel_button, "down": False}})
            time.sleep(0.1)
        if not press:
            return
        events(btn(True))
        time.sleep(0.15)
        events(btn(False))


def qmp_hold(path, seconds, held, keys):
    with socket.socket(socket.AF_UNIX) as conn:
        conn.connect(path)
        reader = conn.makefile("r")
        json.loads(reader.readline())  # greeting

        def send(command, arguments=None):
            message = {"execute": command, **({"arguments": arguments} if arguments else {})}
            conn.sendall(json.dumps(message).encode() + b"\n")
            while True:  # skip events up to the answer
                answer = json.loads(reader.readline())
                if "return" in answer:
                    return
                if "error" in answer:
                    raise RuntimeError(f"{command}: {answer['error']}")

        def key(name, down):
            send("input-send-event", {"events": [
                {"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": name}}}]})
        send("qmp_capabilities")
        key(held, True)
        try:
            time.sleep(0.2)
            for name in keys:
                key(name, True)
                time.sleep(0.1)
                key(name, False)
                time.sleep(0.2)
            time.sleep(seconds)
        finally:
            key(held, False)


def main():
    if sys.argv[1] == "hold":
        qmp_hold(sys.argv[2], float(sys.argv[3]), sys.argv[4], sys.argv[5:])
        return 0
    if sys.argv[1] in ("click", "move", "rclick"):
        qmp_click(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), press=sys.argv[1] != "move",
                  button="right" if sys.argv[1] == "rclick" else "left")
        return 0
    if sys.argv[1] == "scroll":   # SOCKET X Y NOTCHES: the wheel down (up below 0) at X Y
        qmp_click(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), press=False, wheel=int(sys.argv[5]))
        return 0
    command, path, what = sys.argv[1:4]
    box = tuple(int(v) for v in sys.argv[4:8]) or None
    if command in ("count", "count-exact"):
        print(count_text(path, what, box, exact=command == "count-exact"))
        return 0
    found = find_dot(path, what) if command == "dot" else find_text(path, what, box, exact=command == "exact",
                                                                         inside=command == "contains")
    if found is None:
        return 1
    print(*found)
    return 0


if __name__ == "__main__":
    sys.exit(main())
