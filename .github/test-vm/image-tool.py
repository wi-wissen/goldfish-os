#!/usr/bin/env python3
"""Small picture checks for the VM test (needs Pillow).

    image-tool.py changed BEFORE.png AFTER.png
        Prints the share of pixels (0..1) that changed clearly between two
        screenshots, for example because a window opened.
    image-tool.py colour SCREENSHOT.png
        Prints the colour in the middle of the screen as red, green, blue,
        yellow or other, followed by the average RGB value. Used for the
        test videos of make-test-videos.sh.
    image-tool.py colour-file PICTURE.png
        The same for the whole picture (a frame taken from a video file).
    image-tool.py enlarge IN.png OUT.png
        Writes the picture at twice its size, which helps text recognition
        (tesseract) with the small letters of a screenshot.
    image-tool.py enlarge-inverted IN.png OUT.png
        The same in grey with dark and light swapped, for light text on a
        coloured button, which tesseract misses otherwise.
"""

import sys

from PIL import Image, ImageChops, ImageOps, ImageStat

COLOURS = {
    "red": (255, 0, 0),
    "green": (0, 128, 0),  # ffmpeg's "green" is the CSS colour #008000
    "blue": (0, 0, 255),
    "yellow": (255, 255, 0),
}


def changed(before, after):
    a = Image.open(before).convert("RGB")
    b = Image.open(after).convert("RGB")
    if a.size != b.size:
        return 1.0
    difference = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 24 else 0)
    histogram = difference.histogram()
    return histogram[255] / (a.size[0] * a.size[1])


def name_of(rgb):
    # Close to one of the test colours only; the wallpaper's orange is not red.
    best, distance = "other", 60.0 ** 2 * 3
    for name, ref in COLOURS.items():
        d = sum((x - y) ** 2 for x, y in zip(rgb, ref))
        if d < distance:
            best, distance = name, d
    return best


def average(picture, box=None):
    image = Image.open(picture).convert("RGB")
    if box:
        image = image.crop(box)
    return tuple(round(v) for v in ImageStat.Stat(image).mean)


def main(args):
    if len(args) == 3 and args[0] == "changed":
        print(f"{changed(args[1], args[2]):.3f}")
    elif len(args) == 2 and args[0] == "colour":
        width, height = Image.open(args[1]).size
        # A square in the middle, above the taskbar.
        x, y = width // 2, height // 2 - 30
        rgb = average(args[1], (x - 60, y - 60, x + 60, y + 60))
        print(name_of(rgb), *rgb)
    elif len(args) == 2 and args[0] == "colour-file":
        rgb = average(args[1])
        print(name_of(rgb), *rgb)
    elif len(args) == 3 and args[0] == "enlarge":
        image = Image.open(args[1]).convert("RGB")
        image.resize((image.size[0] * 2, image.size[1] * 2), Image.LANCZOS).save(args[2])
    elif len(args) == 3 and args[0] == "enlarge-inverted":
        image = ImageOps.invert(Image.open(args[1]).convert("L"))
        image.resize((image.size[0] * 2, image.size[1] * 2), Image.LANCZOS).save(args[2])
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
