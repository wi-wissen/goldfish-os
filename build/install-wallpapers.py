#!/usr/bin/python3
"""Installs the wallpaper selection into the image (called by
build/50-desktop.sh): the device's default may be one of them (desktop.json
"appearance"), and a person signed in to the school server chooses one in
"Darstellung":

    install-wallpapers.py CONFIG-DIR TARGET-DIR

The pictures of CONFIG-DIR/wallpapers/ (JPEG or PNG) are copied to
TARGET-DIR (pictures larger than 3840x2160 scaled down to fit), each with a
thumbnail of 320x180 pixels in TARGET-DIR/thumbnails/ (cropped to 16:9 from
the middle, made with GdkPixbuf), and listed in TARGET-DIR/wallpapers.json
in the order of the table in CONFIG-DIR/WALLPAPER-CREDITS.md, which also
gives each picture its German and English name:

    [{"id": "beach", "file": "beach.jpg", "thumbnail": "thumbnails/beach.jpg",
      "name": {"de": "Strand", "en": "Beach"}}, ...]

A picture without a line in that table fails the build: every picture
needs its credit. The school's own wallpaper (config/wallpaper.jpg, or the
one of the stick or the school server) is not part of the selection; the
window shows it first, as "school".
"""

import json
import os
import re
import shutil
import sys

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

MAX_SIZE = (3840, 2160)
THUMB_SIZE = (320, 180)
ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*([^|,]+?)\s*,\s*([^|]+?)\s*\|")
ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")


def credits(path):
    """{file: (German name, English name)} in the order of the table."""
    names = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            match = ROW.match(line.strip())
            if match:
                names[match.group(1)] = (match.group(2), match.group(3))
    return names


def thumbnail(pixbuf, target):
    width, height = pixbuf.get_width(), pixbuf.get_height()
    want_w, want_h = THUMB_SIZE
    # The largest 16:9 area from the middle, then scaled.
    crop_w, crop_h = min(width, height * want_w // want_h), min(height, width * want_h // want_w)
    area = pixbuf.new_subpixbuf((width - crop_w) // 2, (height - crop_h) // 2, crop_w, crop_h)
    area.scale_simple(want_w, want_h, GdkPixbuf.InterpType.HYPER).savev(target, "jpeg", ["quality"], ["88"])


def main(config_dir, target_dir):
    source_dir = os.path.join(config_dir, "wallpapers")
    names = credits(os.path.join(config_dir, "WALLPAPER-CREDITS.md"))
    files = sorted(f for f in os.listdir(source_dir) if f.lower().endswith((".jpg", ".jpeg", ".png")))
    missing = [f for f in files if f not in names]
    if missing:
        sys.exit(f"{source_dir}: no line in WALLPAPER-CREDITS.md for {', '.join(missing)}")
    if os.path.isdir(target_dir):
        shutil.rmtree(target_dir)
    os.makedirs(os.path.join(target_dir, "thumbnails"), mode=0o755)
    index = []
    for name in sorted(files, key=list(names).index):
        ident = os.path.splitext(name)[0].lower()
        if not ID.match(ident):
            sys.exit(f"{source_dir}/{name}: use a file name of a-z, 0-9 and hyphens")
        source = os.path.join(source_dir, name)
        info, width, height = GdkPixbuf.Pixbuf.get_file_info(source)
        if info is None or info.get_name() not in ("jpeg", "png"):
            sys.exit(f"{source}: not a JPEG or PNG picture")
        pixbuf = GdkPixbuf.Pixbuf.new_from_file(source).apply_embedded_orientation()
        target = os.path.join(target_dir, name)
        if pixbuf.get_width() > MAX_SIZE[0] or pixbuf.get_height() > MAX_SIZE[1]:
            scale = min(MAX_SIZE[0] / pixbuf.get_width(), MAX_SIZE[1] / pixbuf.get_height())
            scaled = pixbuf.scale_simple(round(pixbuf.get_width() * scale), round(pixbuf.get_height() * scale),
                                         GdkPixbuf.InterpType.HYPER)
            target = os.path.join(target_dir, ident + ".jpg")
            scaled.savev(target, "jpeg", ["quality"], ["90"])
        else:
            shutil.copyfile(source, target)
        os.chmod(target, 0o644)
        thumb = os.path.join("thumbnails", ident + ".jpg")
        thumbnail(pixbuf, os.path.join(target_dir, thumb))
        os.chmod(os.path.join(target_dir, thumb), 0o644)
        german, english = names[name]
        index.append({"id": ident, "file": os.path.basename(target), "thumbnail": thumb,
                      "name": {"de": german, "en": english}})
        print(f"wallpaper {ident}: {width}x{height}, {german} / {english}")
    with open(os.path.join(target_dir, "wallpapers.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.chmod(os.path.join(target_dir, "wallpapers.json"), 0o644)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
