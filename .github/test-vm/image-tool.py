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
    image-tool.py taskbar-inverted IN.png OUT.png
        The taskbar (the bottom 50 pixels) at three times its size, in grey
        with dark and light swapped: white text on the orange pill of the
        classroom indicator, which tesseract misses on the whole screen.
    image-tool.py enlarge-box IN.png OUT.png LEFT TOP RIGHT BOTTOM
        The same for a part of the picture only (pixels), so that text beside
        it (for example a web page behind a menu) does not run into the text
        that is to be read.
    image-tool.py enlarge-changed BEFORE.png AFTER.png OUT.png
        The part of AFTER that differs from BEFORE above the taskbar (a menu
        that opened), in grey at three times its size. Text recognition on that part
        alone reads the dimmed lines of a menu, which it drops now and then
        on the whole screen with the wallpaper around them. Fails when
        nothing changed.
    image-tool.py pill SCREENSHOT.png
        Prints "LEFT TOP RIGHT BOTTOM" of the orange pill in the taskbar (the
        classroom indicator "Bildschirm wird gezeigt"): the widest run of
        columns with orange pixels in the bottom 50 pixels, so that the small
        orange dot beside it does not count. Fails when there is none.
    image-tool.py pill-text SCREENSHOT.png OUT.png
        The pill alone at three times its size, black text on white: every
        pixel that differs clearly from the pill's own colour is black,
        whatever colour the text has. Text recognition misses the text on
        the orange pill on the whole screen.
    image-tool.py changed-box BEFORE.png AFTER.png
        Prints "LEFT TOP RIGHT BOTTOM" of the part of AFTER that differs from
        BEFORE above the taskbar (a menu that opened). Fails when nothing
        changed.
    image-tool.py taskbar-icons SCREENSHOT.png
        Prints one line "LEFT RIGHT" per icon in the left half of the
        taskbar (the bottom 48 pixels): the columns it covers, widened by 8
        pixels. The first is the start button, then the apps in their order.
    image-tool.py slot-diff A.png LEFT RIGHT B.png LEFT RIGHT
        Prints how much two taskbar icons differ: the mean difference (0 to
        255) of the 44 columns around the middle of each slot (as
        taskbar-icons prints them), above the dot rows. Two windows of the
        same app in the same state differ by almost 0.
    image-tool.py icon-box SCREENSHOT.png LEFT RIGHT
        Prints "LEFT TOP RIGHT BOTTOM BACKGROUND DOTS" for the app icon
        between the columns LEFT and RIGHT of the taskbar: the box around
        its coloured pixels, the brightness of the taskbar beside the icon
        (0 is black; brighter under the highlight of the focused app) and
        the number of lit pixels in the taskbar's bottom rows (the dots of a
        running app). The box counts pixels by their colourfulness (largest
        minus smallest channel), which a grey highlight behind the icon does
        not change, so it is the same box whatever the app's state is unless
        the icon itself is drawn at another size or place.
    image-tool.py module-tint APP SCREENSHOT.png
        Prints how many pixels have the colour LibreOffice (26.8) paints
        behind the tabbed interface of APP (writer, calc or impress): the
        module colour mixed with the light dialog colour at the default
        NotebookbarColorTransparency of 150. Zero when the bar is neutral.
"""

import sys

from PIL import Image, ImageChops, ImageOps, ImageStat

COLOURS = {
    "red": (255, 0, 0),
    "green": (0, 128, 0),  # ffmpeg's "green" is the CSS colour #008000
    "blue": (0, 0, 255),
    "yellow": (255, 255, 0),
}


# Measured in the VM test of 12 December 2026 (LibreOffice 26.8.3, Adwaita).
MODULE_TINTS = {
    "writer": (158, 202, 234),  # from #1a85d1
    "calc": (172, 225, 176),  # from #3cbc45
    "impress": (243, 183, 165),  # from #e75729
}


def module_tint(app, picture):
    image = Image.open(picture).convert("RGB")
    tint = MODULE_TINTS[app]
    return sum(
        count
        for count, rgb in image.getcolors(image.size[0] * image.size[1])
        if max(abs(a - b) for a, b in zip(rgb, tint)) <= 8
    )


def changed(before, after):
    a = Image.open(before).convert("RGB")
    b = Image.open(after).convert("RGB")
    if a.size != b.size:
        return 1.0
    difference = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 24 else 0)
    histogram = difference.histogram()
    return histogram[255] / (a.size[0] * a.size[1])


def changed_box(before, after):
    a = Image.open(before).convert("RGB")
    b = Image.open(after).convert("RGB")
    if a.size != b.size:
        return None
    width, height = a.size
    difference = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 24 else 0)
    return difference.crop((0, 0, width, height - 50)).getbbox()


def is_orange(rgb):
    r, g, b = rgb
    return r > 200 and 90 < g < 180 and b < 110


def pill(picture):
    image = Image.open(picture).convert("RGB")
    width, height = image.size
    top = height - 50
    pixels = image.load()
    columns = [sum(1 for y in range(top, height) if is_orange(pixels[x, y])) >= 12 for x in range(width)]
    best, start = None, None
    for x, lit in enumerate(columns + [False]):
        if lit and start is None:
            start = x
        elif not lit and start is not None:
            if best is None or x - start > best[1] - best[0]:
                best = (start, x)
            start = None
    if best is None or best[1] - best[0] < 60:
        return None
    rows = [y for y in range(top, height) if any(is_orange(pixels[x, y]) for x in range(*best))]
    return best[0], rows[0], best[1], rows[-1] + 1


def pill_text(picture, out):
    box = pill(picture)
    if box is None:
        return False
    image = Image.open(picture).convert("RGB").crop(box)
    width, height = image.size
    image = image.resize((width * 3, height * 3), Image.LANCZOS)
    background = (245, 130, 31)
    pixels = image.load()
    grey = Image.new("L", image.size, 255)
    dots = grey.load()
    for y in range(image.size[1]):
        for x in range(image.size[0]):
            if sum(abs(c - o) for c, o in zip(pixels[x, y], background)) > 120 and not is_orange(pixels[x, y]):
                dots[x, y] = 0
    # A white margin helps tesseract with text that touches the edge.
    page = Image.new("L", (grey.size[0] + 40, grey.size[1] + 40), 255)
    page.paste(grey, (20, 20))
    page.save(out)
    return True


def changed_part(before, after):
    a = Image.open(before).convert("RGB")
    b = Image.open(after).convert("RGB")
    if a.size != b.size:
        return None
    width, height = a.size
    difference = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 24 else 0)
    box = difference.crop((0, 0, width, height - 50)).getbbox()
    return b.crop(box).convert("L") if box else None


PANEL = 48  # the taskbar's height
DOT_ROWS = 6  # its bottom rows, where Dash to Panel draws the dots


def taskbar_icons(picture):
    image = Image.open(picture).convert("RGB")
    width, height = image.size
    lit = image.crop((0, height - PANEL, width // 2, height - DOT_ROWS)).convert("L").point(lambda v: 255 if v > 60 else 0)
    columns = [x for x in range(lit.size[0]) if lit.crop((x, 0, x + 1, lit.size[1])).getbbox()]
    runs = []
    for x in columns:
        if runs and x - runs[-1][1] <= 6:
            runs[-1][1] = x
        else:
            runs.append([x, x])
    return [(max(left - 8, 0), right + 8) for left, right in runs if right - left >= 8]


def icon_box(picture, left, right):
    image = Image.open(picture).convert("RGB")
    height = image.size[1]
    slot = image.crop((left, height - PANEL, right + 1, height - DOT_ROWS))
    red, green, blue = slot.split()
    colourful = ImageChops.subtract(
        ImageChops.lighter(ImageChops.lighter(red, green), blue),
        ImageChops.darker(ImageChops.darker(red, green), blue),
    ).point(lambda v: 255 if v > 48 else 0)
    box = colourful.getbbox()
    if box is None:
        return None
    middle = height - PANEL // 2
    background = round(ImageStat.Stat(image.crop((left + 1, middle - 4, left + 4, middle + 4)).convert("L")).mean[0])
    dots = image.crop((left, height - DOT_ROWS, right + 1, height)).convert("L").point(lambda v: 255 if v > 60 else 0)
    return (left + box[0], height - PANEL + box[1], left + box[2], height - PANEL + box[3], background, dots.histogram()[255])


def slot_diff(first, first_left, first_right, second, second_left, second_right):
    slots = []
    for picture, left, right in ((first, first_left, first_right), (second, second_left, second_right)):
        image = Image.open(picture).convert("RGB")
        middle, height = (left + right) // 2, image.size[1]
        slots.append(image.crop((middle - 22, height - PANEL, middle + 22, height - DOT_ROWS)))
    return round(sum(ImageStat.Stat(ImageChops.difference(*slots)).mean) / 3, 1)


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
    elif len(args) == 7 and args[0] == "enlarge-box":
        image = Image.open(args[1]).convert("RGB").crop(tuple(int(v) for v in args[3:7]))
        image.resize((image.size[0] * 2, image.size[1] * 2), Image.LANCZOS).save(args[2])
    elif len(args) == 3 and args[0] == "enlarge-inverted":
        image = ImageOps.invert(Image.open(args[1]).convert("L"))
        image.resize((image.size[0] * 2, image.size[1] * 2), Image.LANCZOS).save(args[2])
    elif len(args) == 3 and args[0] == "taskbar-inverted":
        image = Image.open(args[1]).convert("L")
        width, height = image.size
        image = ImageOps.invert(image.crop((0, height - 50, width, height)))
        image.resize((width * 3, 150), Image.LANCZOS).save(args[2])
    elif len(args) == 4 and args[0] == "enlarge-changed":
        image = changed_part(args[1], args[2])
        if image is None:
            return 1
        image.resize((image.size[0] * 3, image.size[1] * 3), Image.LANCZOS).save(args[3])
    elif len(args) == 2 and args[0] == "pill":
        box = pill(args[1])
        if box is None:
            return 1
        print(*box)
    elif len(args) == 3 and args[0] == "pill-text":
        if not pill_text(args[1], args[2]):
            return 1
    elif len(args) == 3 and args[0] == "changed-box":
        box = changed_box(args[1], args[2])
        if box is None:
            return 1
        print(*box)
    elif len(args) == 2 and args[0] == "taskbar-icons":
        for left, right in taskbar_icons(args[1]):
            print(left, right)
    elif len(args) == 7 and args[0] == "slot-diff":
        print(slot_diff(args[1], int(args[2]), int(args[3]), args[4], int(args[5]), int(args[6])))
    elif len(args) == 4 and args[0] == "icon-box":
        box = icon_box(args[1], int(args[2]), int(args[3]))
        if box is None:
            return 1
        print(*box)
    elif len(args) == 3 and args[0] == "module-tint" and args[1] in MODULE_TINTS:
        print(module_tint(args[1], args[2]))
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
