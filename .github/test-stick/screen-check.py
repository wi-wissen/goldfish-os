#!/usr/bin/env python3
"""Reads the text of the installer's console from a screenshot (run-test.sh)
and checks it.

    screen-check.py FONT IMAGE [--expect TEXT]... [--forbid REGEX]...
                    [--rule] [--margin] [--columns N]

FONT is the console font of the live system (eurlatgr.psfu[.gz], taken from
the stick). Every 8x16 character cell of the screenshot is compared with the
font's glyphs and turned back into the character the glyph stands for: the
exact text as it is seen, not a guess as OCR would make. Text printed before
the font and its Unicode table were loaded comes out as the wrong letters
(for example "ä" as "Ä", "─" as "ì"), just as a person sees it. A cell that
matches no glyph is "?". The text is written next to the picture as
IMAGE.txt. Then:

  --expect TEXT   TEXT appears on the screen (rows joined with spaces, so a
                  sentence may be wrapped)
  --forbid REGEX  REGEX matches nothing on the screen
  --rule          the row under the title (the first row with text) holds
                  an unbroken line "────" of at least 30 characters
  --margin        the rightmost column is empty in every row: long lines
                  are wrapped by the installer, not cut off at the edge or
                  wrapped by the terminal
  --columns N     the screen is N columns wide

Prints PASS lines, or FAIL lines and exits with 1.
"""

import argparse
import gzip
import re
import struct
import sys

from PIL import Image

LIT = 80  # brightness above which a pixel belongs to a character


def read_psf(path):
    """Glyph bitmaps (bytes) and their characters, from a PSF1 or PSF2 font
    with a Unicode table. Returns (width, height, {bitmap: character})."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    if data[:2] == b"\x36\x04":
        mode, height = data[2], data[3]
        count, width, size, offset = (512 if mode & 1 else 256), 8, height, 4
        table, chars = data[offset + count * size:], {}
        glyph = i = 0
        while glyph < count and i + 1 < len(table):
            (value,) = struct.unpack_from("<H", table, i)
            i += 2
            if value == 0xFFFF:
                glyph += 1
            elif value != 0xFFFE:
                chars.setdefault(glyph, []).append(chr(value))
    elif data[:4] == b"\x72\xb5\x4a\x86":
        _, offset, _, count, size, height, width = struct.unpack_from("<7I", data, 4)
        # Per glyph: UTF-8 characters, then sequences after 0xFE, ended by 0xFF.
        chars = {}
        for glyph, entry in enumerate(data[offset + count * size:].split(b"\xff")[:count]):
            text = entry.split(b"\xfe")[0].decode("utf-8", errors="ignore")
            if text:
                chars[glyph] = list(text)
    else:
        sys.exit(f"{path}: not a PSF font")
    row_bytes = (width + 7) // 8
    bitmaps, glyph_of = {}, {}
    for glyph in range(count):
        if glyph not in chars:
            continue
        bitmap = data[offset + glyph * size: offset + glyph * size + row_bytes * height]
        # Of several glyphs that look the same, the lowest character wins
        # (Latin "A" rather than Greek "Α").
        best = min(chars[glyph])
        if bitmap not in bitmaps or best < bitmaps[bitmap]:
            bitmaps[bitmap] = best
        for char in chars[glyph]:
            glyph_of.setdefault(char, bitmap)
    # How a character comes out of the screen: "─" and "—" look the same.
    canonical = {char: bitmaps[bitmap] for char, bitmap in glyph_of.items()}
    return width, height, bitmaps, canonical


def cell_bitmap(grey, x0, y0, width, height):
    row_bytes = (width + 7) // 8
    out = bytearray()
    for y in range(y0, y0 + height):
        bits = 0
        for x in range(row_bytes * 8):
            bits <<= 1
            if x < width and grey.getpixel((x0 + x, y)) > LIT:
                bits |= 1
        out += bits.to_bytes(row_bytes, "big")
    return bytes(out)


def screen_text(font, image):
    width, height, bitmaps, _ = font
    grey = image.convert("L")
    rows = []
    for row in range(grey.height // height):
        rows.append("".join(
            bitmaps.get(cell_bitmap(grey, col * width, row * height, width, height), "?")
            for col in range(grey.width // width)))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("font")
    parser.add_argument("image")
    parser.add_argument("--expect", action="append", default=[])
    parser.add_argument("--forbid", action="append", default=[])
    parser.add_argument("--rule", action="store_true")
    parser.add_argument("--margin", action="store_true")
    parser.add_argument("--columns", type=int)
    args = parser.parse_args()

    font = read_psf(args.font)
    image = Image.open(args.image).convert("RGB")
    rows = screen_text(font, image)
    columns = len(rows[0]) if rows else 0
    with open(args.image + ".txt", "w", encoding="utf-8") as f:
        f.write("\n".join(row.rstrip() for row in rows).rstrip() + "\n")
    print(f"--- {args.image}: {image.width}x{image.height} pixels, {columns} columns")
    used = [row.rstrip() for row in rows]
    while used and not used[-1]:
        used.pop()
    for row in used:
        print(f"|{row}")
    print("---")
    flat = " ".join(" ".join(used).split())
    canonical = font[3]

    def seen(text):
        """TEXT as it comes out of the screen (characters that share a glyph)."""
        return "".join(canonical.get(char, char) for char in text)
    failed = []

    def check(ok, message):
        print(f"{'PASS' if ok else 'FAIL'}: {message}")
        if not ok:
            failed.append(message)

    if args.columns:
        check(columns == args.columns, f"the console has {args.columns} columns ({columns})")
    for text in args.expect:
        check(seen(text) in flat, f"the screen shows \"{text}\"")
    for pattern in args.forbid:
        match = re.search(pattern, flat)
        check(match is None, f"the screen shows nothing like /{pattern}/"
              + (f" (found \"{match.group(0)}\")" if match else ""))
    if args.rule:
        title = next((i for i, row in enumerate(rows) if row.strip()), len(rows))
        under = rows[title + 1] if title + 1 < len(rows) else ""
        check(seen("─") * 30 in under, "the row under the title is an unbroken line ─────")
    if args.margin:
        cut = [i + 1 for i, row in enumerate(rows) if row[-1:] not in ("", " ")]
        check(not cut, "the rightmost column is empty in every row"
              + (f" (not in row {cut[0]}: \"{rows[cut[0] - 1].strip()}\")" if cut else ""))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
