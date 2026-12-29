#!/usr/bin/env python3
"""A screenshot of a VM as soon as its screen rests, instead of after a fixed pause.

    vm-shot.py MONITOR-SOCKET FILE.png [SECONDS]

Presses shift first, which wakes a blanked screen (QEMU's HMP monitor). Then it
looks at the screen until two pictures in a row, 0.4 s apart, are the same and
not black, and writes that picture. A screen that keeps moving, or stays
black, is taken after SECONDS (default 4) as it is: the pause every screenshot
of these tests had before. It does not know what should be on the screen: a
window that takes longer to open needs a wait of its own in the test.

QEMU answers a command with its prompt when it is done, so the file is complete
when this program ends. Needs the rights to use the socket (sudo).
"""

import os
import re
import socket
import sys
import time

PROMPT = b"(qemu) "
APART = 0.4


class Monitor:
    def __init__(self, path):
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.socket.settimeout(30)
        self.socket.connect(path)
        self.answer()

    def answer(self):
        data = b""
        while not data.endswith(PROMPT):
            part = self.socket.recv(65536)
            if not part:
                raise SystemExit("vm-shot.py: QEMU closed the monitor")
            data += part
        return data

    def run(self, command):
        self.socket.sendall(command.encode() + b"\n")
        said = self.answer()
        if b"Error" in said:
            raise SystemExit(f"vm-shot.py: {command}: {said.decode(errors='replace')}")


def is_black(ppm):
    """A blanked screen. QEMU writes binary PPM: "P6", width, height, 255, pixels."""
    header = re.match(rb"P6\s+\d+\s+\d+\s+\d+\s", ppm)
    pixels = ppm[header.end():] if header else ppm
    return pixels.count(0) == len(pixels)


def wait_for_rest(look, seconds, clock=time.monotonic, pause=time.sleep):
    """True once two pictures in a row are the same and not black; False after SECONDS."""
    end = clock() + seconds
    before = None
    while True:
        now = look()
        if now == before and not is_black(now):
            return True
        if clock() >= end:
            return False
        before = now
        pause(APART)


def main():
    monitor = Monitor(sys.argv[1])
    path = os.path.abspath(sys.argv[2])
    seconds = float(sys.argv[3]) if len(sys.argv) > 3 else 4
    looked = f"{path}.look"

    def look():
        monitor.run(f"screendump {looked}")
        with open(looked, "rb") as file:
            return file.read()

    monitor.run("sendkey shift")
    time.sleep(APART)
    try:
        wait_for_rest(look, seconds)
        monitor.run(f"screendump {path} -f png")
    finally:
        if os.path.exists(looked):
            os.unlink(looked)


if __name__ == "__main__":
    main()
