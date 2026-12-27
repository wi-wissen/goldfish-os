#!/usr/bin/env python3
"""Throwaway: are windows missing on the pictures of a faster test? compare.py OLD NEW"""
import concurrent.futures, os, re, subprocess, sys
from PIL import Image, ImageChops

old, new = sys.argv[1:3]


def pictures(top):
    return {os.path.relpath(os.path.join(d, f), top) for d, _, fs in os.walk(top) for f in fs if f.endswith(".png")}


def words(path):
    text = subprocess.run(["tesseract", path, "-", "--psm", "11", "-l", "deu+eng"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout
    # Letters only: random passwords, codes, times and versions differ in every run.
    return {w for w in re.findall(r"[^\W\d_]{4,}", text)}


def look(name):
    a, b = (Image.open(os.path.join(top, name)).convert("RGB") for top in (old, new))
    if a.size != b.size:
        return name, 1.0, 0.0, words(os.path.join(old, name)), words(os.path.join(new, name))
    mask = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 24 else 0)
    changed = mask.histogram()[255] / (a.width * a.height)
    small = b.quantize(32).convert("RGB").getcolors(1 << 20)
    one = max(n for n, _ in small) / (b.width * b.height)
    return name, changed, one, words(os.path.join(old, name)), words(os.path.join(new, name))


a, b = pictures(old), pictures(new)
print(f"{len(a)} old, {len(b)} new, {len(a & b)} pairs")
print("only old, without the website's:", sorted(n for n in a - b if not n.startswith("site-shots")))
print("only new:", sorted(b - a))
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    rows = list(pool.map(look, sorted(a & b)))
suspicious = []
for name, changed, one, w_old, w_new in rows:
    lost = w_old - w_new
    share = len(lost) / len(w_old) if w_old else 0
    flag = one > 0.97 or (len(lost) >= 4 and share > 0.3) or (w_old and not w_new)
    print(f"{'!!' if flag else '  '} {name}: {changed:6.1%} different, one colour {one:4.0%}, words {len(w_old)} -> {len(w_new)}, lost {len(lost)}")
    if flag:
        suspicious.append((name, sorted(lost)[:40], sorted(w_new - w_old)[:25]))
print(f"\n{len(suspicious)} to look at")
for name, lost, more in suspicious:
    print(f"{name}\n   only old: {' '.join(lost)}\n   only new: {' '.join(more)}")
