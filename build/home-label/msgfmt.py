#!/usr/bin/python3
"""Compiles a small .po file (single-line msgid/msgstr pairs only) into a
GNU .mo catalog, and checks it with Python's own reader.

    msgfmt.py FILE.po OUT.mo
"""

import ast
import gettext
import struct
import sys


def parse(path):
    entries, msgid = {}, None
    with open(path, encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, _, value = line.partition(" ")
            if key not in ("msgid", "msgstr") or not value.startswith('"'):
                sys.exit(f"{path}, line {number}: only single-line msgid/msgstr pairs are supported")
            text = ast.literal_eval(value)
            if key == "msgid":
                msgid = text
            elif msgid is None:
                sys.exit(f"{path}, line {number}: msgstr without msgid")
            else:
                entries[msgid], msgid = text, None
    return entries


def write(entries, out):
    keys = sorted(entries)
    ids = [k.encode() for k in keys]
    strs = [entries[k].encode() for k in keys]
    count = len(keys)
    start = 7 * 4 + 16 * count
    ids_data = b"".join(i + b"\0" for i in ids)
    table_ids, offset = [], start
    for i in ids:
        table_ids += [len(i), offset]
        offset += len(i) + 1
    table_strs = []
    for s in strs:
        table_strs += [len(s), offset]
        offset += len(s) + 1
    with open(out, "wb") as f:
        f.write(struct.pack("<7I", 0x950412DE, 0, count, 28, 28 + 8 * count, 0, 0))
        f.write(struct.pack(f"<{2 * count}I", *table_ids))
        f.write(struct.pack(f"<{2 * count}I", *table_strs))
        f.write(ids_data)
        f.write(b"".join(s + b"\0" for s in strs))


entries = parse(sys.argv[1])
write(entries, sys.argv[2])
with open(sys.argv[2], "rb") as f:
    catalog = gettext.GNUTranslations(f)
for msgid, msgstr in entries.items():
    if msgid and catalog.gettext(msgid) != msgstr:
        sys.exit(f"{sys.argv[2]}: {msgid!r} reads back as {catalog.gettext(msgid)!r}")
