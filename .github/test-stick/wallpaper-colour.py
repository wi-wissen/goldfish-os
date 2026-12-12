#!/usr/bin/env python3
"""Share of magenta pixels on the desktop in a screenshot (needs Pillow).

    wallpaper-colour.py SCREENSHOT.png

Prints a number from 0 to 1: the share of pixels above the taskbar (the
upper 90 % of the screen) that are close to magenta (255, 0, 255), the
colour of the test wallpaper that run-test.sh puts on the stick.
"""

import sys

from PIL import Image


def main(path):
    image = Image.open(path).convert("RGB")
    width, height = image.size
    area = image.crop((0, 0, width, int(height * 0.9))).resize((width // 8, int(height * 0.9) // 8))
    pixels = list(area.getdata())
    magenta = sum(1 for r, g, b in pixels if r > 200 and b > 200 and g < 60)
    print(f"{magenta / len(pixels):.3f}")


if __name__ == "__main__":
    main(sys.argv[1])
