#!/usr/bin/python3
"""Makes the pictures of the guides on the website from the VM tests' screenshots.

    python3 build/site-shots.py DIR [DIR ...]

Each DIR holds screenshots as PNG files (1920x1080): the folder site-shots/
of the artifacts of a school server test (.github/test-vm/server-site-shots.sh),
or any other folder with pictures a guide names. For every picture named in
build/site-guides/*.py ("img", from the file "src".png, cut as "crop" says)
whose source is in one of the folders, it writes
site/img/server/IMG-WIDTH.webp (or in the folder the guide names with
"images") in the full width of the cut and in 800 and 480 pixels. Pictures whose source is in none of the folders stay as they are.

"crop": "window" cuts to the window on the screen (the light area in the
middle of the wallpaper) with a margin of wallpaper around it; ["window", x,
y, width, height] cuts that part of the window, counted from the window's top
left corner, so that the text in it stays readable on the page; [x, y, width,
height] cuts exactly that part of the screen; without "crop" the picture
stays whole.

Needs Pillow (python3-pillow); only this script does, not the site's checks.
Run build/site-docs.py afterwards: the pages take the pictures' sizes from the
files.
"""

import glob
import os
import runpy
import sys

from PIL import Image, ImageChops

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO, "site/img/server")
MARGIN = 48
WIDTHS = (800, 480)


def run(values, least, gap=16):
    """The longest run of values >= LEAST as (start, end); up to GAP lower
    values in a row do not end a run (a coloured bar across a window)."""
    best, start, last = (0, 0), None, None
    for i, value in enumerate(list(values) + [0] * (gap + 1)):
        if value >= least:
            if start is None:
                start = i
            last = i
        elif start is not None and i - last > gap:
            if last + 1 - start > best[1] - best[0]:
                best = (start, last + 1)
            start = None
    return best


def window_box(image):
    """The box of the window on a screenshot: the columns and rows that are
    mostly light and without colour (also a window dimmed behind a dialog)."""
    r, g, b = image.split()
    low = ImageChops.darker(ImageChops.darker(r, g), b)
    high = ImageChops.lighter(ImageChops.lighter(r, g), b)
    light = low.point(lambda v: 255 if v >= 170 else 0)
    grey = ImageChops.subtract(high, low).point(lambda v: 255 if v <= 10 else 0)
    mask = ImageChops.multiply(light, grey)
    width, height = mask.size
    left, right = run(mask.resize((width, 1), Image.BOX).tobytes(), 255 * 0.15)
    if right - left < 100:
        raise SystemExit("no window found")
    top, bottom = run(mask.crop((left, 0, right, height)).resize((1, height), Image.BOX).tobytes(), 255 * 0.5)
    left, right = run(mask.crop((0, top, width, bottom)).resize((width, 1), Image.BOX).tobytes(), 255 * 0.5)
    return (left - MARGIN, top - MARGIN, right + MARGIN, bottom + MARGIN)


def main():
    folders = sys.argv[1:]
    if not folders:
        sys.exit(__doc__)
    shots = {}
    for path in sorted(glob.glob(os.path.join(REPO, "build/site-guides/*.py"))):
        def collect(node):
            if isinstance(node, dict):
                if "img" in node and "src" in node:
                    shots[node["img"]] = dict(node, out=out)
                for value in node.values():
                    collect(value)
            elif isinstance(node, (list, tuple)):
                for value in node:
                    collect(value)
        page = runpy.run_path(path)["PAGE"]
        out = os.path.join(REPO, "site", page["images"]) if "images" in page else OUT
        collect(page)
    for name, shot in sorted(shots.items()):
        out = shot["out"]
        os.makedirs(out, exist_ok=True)
        source = next((f for f in (os.path.join(d, shot["src"] + ".png") for d in folders) if os.path.exists(f)), None)
        if source is None:
            print(f"{name}: no {shot['src']}.png in the folders, left as it is")
            continue
        image = Image.open(source).convert("RGB")
        crop = shot.get("crop")
        if crop and (crop == "window" or crop[0] == "window"):
            try:
                box = window_box(image)
            except SystemExit as error:
                sys.exit(f"{source}: {error}")
            box = (max(box[0], 0), max(box[1], 0), min(box[2], image.width), min(box[3], image.height))
            if crop != "window":
                left, top = box[0] + MARGIN + crop[1], box[1] + MARGIN + crop[2]  # windows are not at the screen's edge
                box = (left, top, left + crop[3], top + crop[4])
            image = image.crop(box)
        elif crop:
            image = image.crop((crop[0], crop[1], crop[0] + crop[2], crop[1] + crop[3]))
        for old in glob.glob(os.path.join(out, name + "-*.webp")):
            os.remove(old)
        for width in sorted({image.width, *(w for w in WIDTHS if w < image.width)}):
            scaled = image if width == image.width else image.resize(
                (width, round(image.height * width / image.width)), Image.LANCZOS)
            scaled.save(os.path.join(out, f"{name}-{width}.webp"), "WEBP", quality=84, method=6)
        print(f"{name}: {image.width}x{image.height} from {os.path.relpath(source)}")


if __name__ == "__main__":
    main()
