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
"""

import subprocess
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


def find_text(path, word, box=None):
    image = Image.open(path).convert("L")
    left0, top0 = 0, 0
    if box:
        left0, top0 = box[0], box[1]
        image = image.crop(box)
    # Text recognition misses some words at one size or contrast and finds
    # them at another: dark text on light windows, light text on the menus.
    for scale in (2, 3):
        big = image.resize((image.width * scale, image.height * scale), Image.LANCZOS)
        for version in (big, ImageOps.invert(big)):
            with tempfile.NamedTemporaryFile(suffix=".png") as f:
                version.save(f.name)
                tsv = subprocess.run(["tesseract", f.name, "-", "-l", "deu+eng", "tsv"],
                                     capture_output=True, text=True).stdout
            for line in tsv.splitlines()[1:]:
                fields = line.split("\t")
                if len(fields) < 12 or not fields[11].strip():
                    continue
                if fields[11].strip().startswith(word):
                    left, top, w, h = (int(v) for v in fields[6:10])
                    return left0 + (left + w // 2) // scale, top0 + (top + h // 2) // scale
    return None


def main():
    command, path, what = sys.argv[1:4]
    box = tuple(int(v) for v in sys.argv[4:8]) or None
    found = find_dot(path, what) if command == "dot" else find_text(path, what, box)
    if found is None:
        return 1
    print(*found)
    return 0


if __name__ == "__main__":
    sys.exit(main())
